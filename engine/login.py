"""登录：单个交互式登录页 —— 实时二维码 + 用户亲手操作（页面直连）。

网页端四个能力，全部来自同一个浏览器会话：
1. 实时二维码：每 2 秒从登录弹窗抓一次二维码，内容变化即回传网页；
   二维码过期时自动点页面上的「刷新」，保证网页里看到的一直是最新码。
   整个登录页一小时自动无感续期一次（重载登录页），直到登录完成或被取消，
   因此二维码在网页上「不会过期」。
2. 页面直连：抖音登录页实时画面回传网页，用户的点按/拖动/键盘原样回放（含滑块）。
3. 手机号填入：用户从网页输入手机号，引擎切到「验证码登录」页签直接填进输入框。
4. 验证码登录（第二选择）：网页点「发送验证码」→ 引擎填手机号并点「获取验证码」；
   收到短信后网页提交验证码 → 引擎填码并点「登录」，完成后自动保存登录态。

抖音风控要点（2026-12 实测）：
1. 直接访问 /chat 时二维码接口会被风控拦截，只显示抖音符 logo。
   必须先访问首页，等 ttwid / __ac_signature 等 cookie 就位，再进 /chat。
2. 二维码是弹窗内一个约 178px 的方形 <img>，类名是哈希值、不能写死；
   按「尺寸 + 方形 + 可见」几何定位，再用像素分布校验不是空白占位图。
3. 无头（headless）模式大概率拿到空白二维码；云端请用 Xvfb 跑有头模式。
4. 受控输入会吞逐字键盘输入，整段插入请用 keyboard.insertText。
5. 海外机房 IP 提交短信验证码常见「系统繁忙」风控拦截；页面直连模式下如实提示用户重试。
"""
from __future__ import annotations

import asyncio
import io
import time
from pathlib import Path
from typing import Callable

from playwright.async_api import BrowserContext, Page, async_playwright

from engine.browser import (
    DOUYIN_HOME_URL,
    chromium_launch_args,
    detect_logged_in,
    save_storage_state,
)
from engine.selectors import DOUYIN_CHAT_URL

HOME_COOKIE_WAIT_SECONDS = 12
VIEW_FLOW_TIMEOUT_SECONDS = 3600
LOGIN_HARD_LIMIT_SECONDS = 12 * 3600
VIEW_SCREEN_INTERVAL = 1.2
VIEW_WIDTH = 1280
VIEW_HEIGHT = 900
SMS_PHONE_INPUT = 'input[placeholder="请输入手机号"]'
SMS_AREA_CODE_INPUT = 'input[name="web-login-area-code-input"]'
SMS_CODE_INPUT = 'input[placeholder*="验证码"]'
QR_CAPTURE_INTERVAL = 2.0
QR_REFRESH_INTERVAL = 4.0
QR_MISSING_REOPEN_SECONDS = 30
SMS_GUARD_SECONDS = 600

_SMS_SEND_TEXTS = ("获取验证码", "获取短信验证码", "发送验证码", "重新获取验证码", "重新获取", "重新发送")
_SMS_LOGIN_TEXTS = ("登录", "立即登录", "验证并登录")

_QR_CANDIDATES_JS = """() => {
  const out = [];
  document.querySelectorAll('img').forEach((el, index) => {
    const r = el.getBoundingClientRect();
    if (r.width >= 120 && r.width <= 300 && r.height >= 120 && r.height <= 300 &&
        Math.abs(r.width - r.height) <= 8 && r.x >= 0 && r.y >= 0 &&
        r.right <= innerWidth && r.bottom <= innerHeight) {
      out.push({index, x: Math.round(r.x), y: Math.round(r.y),
                w: Math.round(r.width), h: Math.round(r.height)});
    }
  });
  return out;
}"""

_QR_SQUARE_DIV_JS = """() => {
  const out = [];
  document.querySelectorAll('div').forEach((el, index) => {
    const r = el.getBoundingClientRect();
    if (r.width >= 150 && r.width <= 220 && Math.abs(r.width - r.height) <= 10 &&
        r.x >= 0 && r.y >= 0 && r.right <= innerWidth && r.bottom <= innerHeight) {
      out.push({index, x: Math.round(r.x), y: Math.round(r.y),
                w: Math.round(r.width), h: Math.round(r.height), kids: el.childElementCount});
    }
  });
  return out;
}"""

# 二维码过期后页面上出现的刷新入口（点一下换新码）
_REFRESH_QR_JS = """() => {
  const els = document.querySelectorAll('div,span,p,button,a');
  for (const el of els) {
    if (el.childElementCount) continue;
    const t = (el.textContent || '').trim();
    if (t === '点击刷新' || t === '刷新二维码' || t === '二维码已失效') {
      const r = el.getBoundingClientRect();
      if (r.width > 24 && r.height > 12 && r.top >= 0 && r.bottom <= innerHeight) {
        el.click();
        return t;
      }
    }
  }
  return '';
}"""

_CLICK_TEXT_JS = """(texts) => {
  const els = document.querySelectorAll('div,span,p,button,a');
  const hits = [];
  for (const text of texts) {
    for (const el of els) {
      if (el.childElementCount) continue;
      if ((el.textContent || '').trim() !== text) continue;
      const r = el.getBoundingClientRect();
      if (r.width > 10 && r.height > 5 && r.top >= 0 && r.bottom <= innerHeight) {
        hits.push({text: text, x: r.left + r.width / 2, y: r.top + r.height / 2});
        break;
      }
    }
  }
  return hits;
}"""

_BUSY_TEXT_JS = """() => {
  const t = document.body ? document.body.innerText : '';
  const hits = [];
  for (const m of ['系统繁忙', '请稍后再试', '登录失败']) if (t.includes(m)) hits.push(m);
  return hits;
}"""


async def interactive_login_view(
    state_path: Path,
    report: Callable[[str, str], None],
    commands: "asyncio.Queue[tuple[str, str]]",
    on_qr: Callable[[bytes], None] | None = None,
    on_screen: Callable[[bytes], None] | None = None,
    headless: bool = False,
) -> None:
    """打开 /chat 登录弹窗并持续回传画面与二维码，由用户亲手完成登录。

    commands 队列收到的命令（tag, value）：
      ("tap", "x,y")            点击视口坐标
      ("drag", "x1,y1;x2,y2;…") 按用户拖拽轨迹回放鼠标
      ("text", "…")             向页面当前焦点输入文字
      ("enter", "")             回车
      ("phone", "13800001111")  切到验证码登录页签并把手机号填进输入框
      ("sms-send", "138…")      填入手机号并点「获取验证码」
      ("sms-verify", "123456")  填入短信验证码并点「登录」
    on_qr 传空 bytes 表示二维码已不在页面上（例如用户切到了别的登录页签）。

    登录页存活策略：单页周期 1 小时，到期自动重载登录页续期（对外状态不变），
    12 小时无结果才彻底放弃；登录弹窗被收起且 30 秒无新码、10 分钟无短信操作时
    自动重开弹窗，二维码始终可用。
    """
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(**chromium_launch_args(headless))
        context = await browser.new_context(
            locale="zh-CN",
            viewport={"width": VIEW_WIDTH, "height": VIEW_HEIGHT},
        )
        page = await context.new_page()
        try:
            report("launching", "正在打开抖音首页…")
            await page.goto(DOUYIN_HOME_URL, wait_until="commit", timeout=30_000)
            await _wait_home_cookies(context, HOME_COOKIE_WAIT_SECONDS)

            hard_deadline = time.time() + LOGIN_HARD_LIMIT_SECONDS
            cycle = 0
            while time.time() < hard_deadline:
                cycle += 1
                if cycle == 1:
                    report("launching", "正在打开登录页面…")
                else:
                    report("interactive", "登录页已自动续期：二维码持续实时刷新，不会过期")
                try:
                    await page.goto(DOUYIN_CHAT_URL, wait_until="domcontentloaded", timeout=45_000)
                except Exception:
                    await asyncio.sleep(3)
                    continue

                ready = False
                deadline = time.time() + 45
                while time.time() < deadline:
                    try:
                        if await page.locator(SMS_PHONE_INPUT).first.is_visible(timeout=1_500):
                            ready = True
                            break
                    except Exception:
                        pass
                    if await _login_modal_visible(page):
                        ready = True
                        break
                    await asyncio.sleep(1)
                if not ready:
                    report("launching", "登录页加载有点慢，正在重试…")
                    await asyncio.sleep(2)
                    continue

                report("interactive", "登录页已就绪：可直接扫二维码，或在画面上操作登录页")

                cycle_deadline = time.time() + VIEW_FLOW_TIMEOUT_SECONDS
                last_screen_at = 0.0
                last_busy_at = 0.0
                last_qr_at = 0.0
                last_refresh_at = 0.0
                last_qr_bytes: bytes | None = None
                qr_missing_since: float | None = None
                last_sms_at = 0.0
                warned_busy: dict[str, float] = {}

                while time.time() < cycle_deadline:
                    if await detect_logged_in(context):
                        await asyncio.sleep(1.5)
                        if await detect_logged_in(context):
                            await save_storage_state(context, state_path)
                            report("ok", "登录状态已保存，可以开始续火花")
                            return

                    now = time.time()
                    if on_screen is not None and now - last_screen_at >= VIEW_SCREEN_INTERVAL:
                        last_screen_at = now
                        try:
                            shot = await page.screenshot(type="jpeg", quality=45, timeout=5_000)
                            on_screen(shot)
                        except Exception:
                            pass

                    if on_qr is not None and now - last_qr_at >= QR_CAPTURE_INTERVAL:
                        last_qr_at = now
                        qr = await _capture_qr(page)
                        if qr:
                            qr_missing_since = None
                            if qr != last_qr_bytes:
                                last_qr_bytes = qr
                                on_qr(qr)
                        elif last_qr_bytes is not None:
                            if qr_missing_since is None:
                                qr_missing_since = now
                            elif now - qr_missing_since >= 6:
                                last_qr_bytes = None
                                on_qr(b"")

                    if now - last_refresh_at >= QR_REFRESH_INTERVAL:
                        last_refresh_at = now
                        try:
                            await page.evaluate(_REFRESH_QR_JS)
                        except Exception:
                            pass

                    # 弹窗被收起/关闭且长时间没有短信操作时，回到外层重开登录弹窗。
                    if (
                        qr_missing_since is not None
                        and now - qr_missing_since >= QR_MISSING_REOPEN_SECONDS
                        and now - last_sms_at >= SMS_GUARD_SECONDS
                    ):
                        report("interactive", "登录弹窗似乎被收起了，正在自动重新打开…")
                        break

                    if now - last_busy_at >= 3.0:
                        last_busy_at = now
                        try:
                            busy_hits = await page.evaluate(_BUSY_TEXT_JS) or []
                        except Exception:
                            busy_hits = []
                        for hit in busy_hits:
                            if now - warned_busy.get(hit, 0.0) >= 120:
                                warned_busy[hit] = now
                                report("interactive",
                                       f"抖音提示「{hit}」：多与服务器 IP 被风控有关，请稍等片刻重试")
                                break

                    try:
                        tag, value = await asyncio.wait_for(commands.get(), timeout=0.4)
                    except asyncio.TimeoutError:
                        continue

                    acted = False
                    try:
                        if tag == "tap":
                            x_text, _, y_text = value.partition(",")
                            x, y = float(x_text), float(y_text)
                            if not await _js_tap(page, x, y):
                                await page.mouse.click(x, y)
                            acted = True
                        elif tag == "drag":
                            points = []
                            for pair in value.split(";"):
                                x_text, _, y_text = pair.partition(",")
                                try:
                                    points.append((float(x_text), float(y_text)))
                                except ValueError:
                                    continue
                            if len(points) >= 2:
                                if not await _js_drag(page, points):
                                    await _replay_drag(page, points)
                                acted = True
                        elif tag == "text" and value:
                            # 逐字键盘输入会被抖音的受控输入吞字，整段插入更可靠
                            await page.keyboard.insert_text(value)
                            if not await _text_landed(page, value):
                                await page.evaluate(_JS_INSERT_TEXT, value)
                            acted = True
                        elif tag == "enter":
                            await page.keyboard.press("Enter")
                            acted = True
                        elif tag == "phone" and value:
                            await _fill_phone(page, value)
                            report("interactive", "手机号已填入：请点画面里的「获取验证码」")
                            acted = True
                        elif tag == "sms-send" and value:
                            last_sms_at = time.time()
                            await _fill_phone(page, value)
                            await asyncio.sleep(0.3)
                            # 抖音在输入层拦掉受信任鼠标事件，合成指针序列才能触发按钮
                            clicked = await _js_full_click(page, _SMS_SEND_TEXTS)
                            if not clicked:
                                clicked = await _click_first_text(page, _SMS_SEND_TEXTS)
                            effect = ""
                            if clicked:
                                deadline = time.time() + 6
                                while time.time() < deadline:
                                    await asyncio.sleep(1.0)
                                    effect = await _sms_effect(page)
                                    if effect:
                                        break
                            if effect:
                                report("interactive", f"已点「{clicked}」：{effect}")
                            elif clicked:
                                report("interactive",
                                       "已点「获取验证码」但没有页面反馈：请留意手机短信；"
                                       "若一分钟内没收到，稍后再点一次发送")
                            else:
                                report("interactive",
                                       "手机号已填入，但没找到可点的「获取验证码」按钮：请在画面里手动点一下")
                            acted = True
                        elif tag == "sms-verify" and value:
                            last_sms_at = time.time()
                            await _fill_code(page, value)
                            clicked = await _js_full_click(page, _SMS_LOGIN_TEXTS)
                            if not clicked:
                                clicked = await _click_first_text(page, _SMS_LOGIN_TEXTS)
                            if not clicked:
                                await page.keyboard.press("Enter")
                            report("interactive", "验证码已提交：正在登录，请稍候…")
                            acted = True
                    except Exception:
                        acted = False
                        if tag == "phone":
                            report("interactive",
                                   "手机号填入失败：请先在画面里点一下「验证码登录」页签，再点「填入页面」")
                        elif tag in ("sms-send", "sms-verify"):
                            report("interactive", "这一步没点到：请直接在画面里手动完成操作")

                    if acted and on_screen is not None:
                        last_screen_at = time.time()
                        try:
                            shot = await page.screenshot(type="jpeg", quality=45, timeout=5_000)
                            on_screen(shot)
                        except Exception:
                            pass
                # 单页周期结束 → 外层重载登录页续期，二维码继续刷新。
            raise TimeoutError("登录页长时间无操作，已自动关闭；重新打开即可继续扫码")
        finally:
            try:
                await context.close()
            except Exception:
                pass
            try:
                await browser.close()
            except Exception:
                pass


async def _wait_home_cookies(context: BrowserContext, timeout_seconds: int) -> None:
    """等首页把关键风控 cookie 写进来，否则二维码接口不返回图片。"""
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        try:
            cookies = await context.cookies(DOUYIN_HOME_URL)
        except Exception:
            cookies = []
        names = {cookie.get("name") for cookie in cookies}
        if "ttwid" in names:
            return
        await asyncio.sleep(1)


async def _login_modal_visible(page: Page) -> bool:
    try:
        return await page.get_by_text("扫码登录").first.is_visible()
    except Exception:
        return False


async def _capture_qr(page: Page) -> bytes | None:
    """几何定位二维码 <img>，逐候选截图并用像素分布校验，拒绝空白占位图。"""
    try:
        candidates = await page.evaluate(_QR_CANDIDATES_JS) or []
    except Exception:
        candidates = []
    imgs = page.locator("img")
    for item in sorted(candidates, key=lambda c: -c["w"]):
        try:
            shot = await imgs.nth(int(item["index"])).screenshot(type="png", timeout=3_000)
        except Exception:
            continue
        if shot and not _looks_blank(shot):
            return shot

    # 备用：弹窗左侧的 180×180 方形容器（二维码自身尚未挂载 img 时容器可能有内容）
    try:
        squares = await page.evaluate(_QR_SQUARE_DIV_JS) or []
    except Exception:
        squares = []
    divs = page.locator("div")
    for item in sorted(squares, key=lambda c: c["kids"]):
        try:
            shot = await divs.nth(int(item["index"])).screenshot(type="png", timeout=3_000)
        except Exception:
            continue
        if shot and not _looks_blank(shot):
            return shot
    return None


def _looks_blank(png: bytes) -> bool:
    if len(png) < 512:
        return True
    try:
        from PIL import Image

        image = Image.open(io.BytesIO(png)).convert("L")
        histogram = image.histogram()
        total = sum(histogram) or 1
        dark_ratio = sum(histogram[:90]) / total
        return dark_ratio < 0.12
    except Exception:
        return len(png) < 2_000


async def _replay_drag(page: Page, points: list[tuple[float, float]]) -> None:
    """按用户手指轨迹回放拖动（滑块验证依赖真实的移动曲线）。"""
    def clamp(x: float, y: float) -> tuple[float, float]:
        return min(max(x, 0.0), VIEW_WIDTH - 1.0), min(max(y, 0.0), VIEW_HEIGHT - 1.0)

    first_x, first_y = clamp(*points[0])
    await page.mouse.move(first_x, first_y)
    await page.mouse.down()
    for x, y in points[1:]:
        cx, cy = clamp(x, y)
        await page.mouse.move(cx, cy)
        await asyncio.sleep(0.01)
    await page.mouse.up()


async def _click_first_text(page: Page, texts: tuple[str, ...]) -> str:
    """按可见文本用真实鼠标点击（不可被拦截的页面/环境兜底）。"""
    for text in texts:
        try:
            locator = page.get_by_text(text, exact=True)
            total = await locator.count()
        except Exception:
            total = 0
        for index in range(min(total, 4)):
            element = locator.nth(index)
            try:
                if not await element.is_visible():
                    continue
                await element.click(timeout=1_800)
                return text
            except Exception:
                continue
    try:
        hits = await page.evaluate(_CLICK_TEXT_JS, list(texts)) or []
    except Exception:
        hits = []
    for hit in hits:
        try:
            await page.mouse.click(float(hit["x"]), float(hit["y"]))
            return str(hit.get("text") or "")
        except Exception:
            continue
    return ""


async def _js_tap(page: Page, x: float, y: float) -> bool:
    """按坐标派发合成指针序列（穿透抖音对受信任鼠标事件的拦截）。"""
    try:
        return bool(
            await page.evaluate(
                """([x, y]) => {
  const el = document.elementFromPoint(x, y);
  if (!el) return false;
  const base = {bubbles: true, cancelable: true, composed: true, view: window, button: 0, clientX: x, clientY: y};
  const ptr = {pointerId: 1, pointerType: 'mouse', isPrimary: true};
  el.dispatchEvent(new PointerEvent('pointerover', {...base, ...ptr, buttons: 0}));
  el.dispatchEvent(new PointerEvent('pointerdown', {...base, ...ptr, buttons: 1}));
  el.dispatchEvent(new MouseEvent('mousedown', {...base, buttons: 1, detail: 1}));
  el.dispatchEvent(new PointerEvent('pointerup', {...base, ...ptr, buttons: 0}));
  el.dispatchEvent(new MouseEvent('mouseup', {...base, buttons: 0, detail: 1}));
  el.dispatchEvent(new MouseEvent('click', {...base, buttons: 0, detail: 1}));
  // 合成事件不会触发浏览器默认聚焦：手动聚焦输入框，保证后续打字有落点
  try {
    const label = el.closest('label');
    const editable = el.closest('input,textarea,select,[contenteditable=""],[contenteditable="true"]')
      || (label && label.control)
      || (el.querySelector ? el.querySelector('input,textarea,[contenteditable=""],[contenteditable="true"]') : null);
    if (editable) editable.focus();
  } catch (e) {}
  return true;
}""",
                [x, y],
            )
        )
    except Exception:
        return False


_JS_INSERT_TEXT = """(text) => {
  const a = document.activeElement;
  if (!a) return false;
  if (a.isContentEditable) {
    try { document.execCommand('insertText', false, text); return true; } catch (e) { return false; }
  }
  if (!a.matches || !a.matches('input,textarea')) return false;
  const proto = a.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
  setter.call(a, (a.value || '') + text);
  a.dispatchEvent(new Event('input', {bubbles: true}));
  return true;
}"""


async def _text_landed(page: Page, text: str) -> bool:
    """校验整段文字确实进了当前聚焦的输入框（受控输入会静默吞字）。"""
    tail = text[-20:]
    try:
        return bool(
            await page.evaluate(
                """(tail) => {
  const a = document.activeElement;
  if (!a) return false;
  if (a.isContentEditable) return (a.innerText || '').includes(tail);
  if (a.tagName === 'INPUT' || a.tagName === 'TEXTAREA') return (a.value || '').includes(tail);
  return false;
}""",
                tail,
            )
        )
    except Exception:
        return False


async def _js_drag(page: Page, points: list[tuple[float, float]]) -> bool:
    """按轨迹派发合成拖动序列（滑块验证用；事件冒泡到 window 级监听）。"""
    try:
        return bool(
            await page.evaluate(
                """(points) => {
  const [first] = points;
  const el = document.elementFromPoint(first[0], first[1]);
  if (!el) return false;
  const opts = (x, y, buttons) => ({bubbles: true, cancelable: true, composed: true, view: window, button: 0, clientX: x, clientY: y, buttons});
  const ptr = {pointerId: 1, pointerType: 'mouse', isPrimary: true};
  el.dispatchEvent(new PointerEvent('pointerover', {...opts(first[0], first[1], 0), ...ptr}));
  el.dispatchEvent(new PointerEvent('pointerdown', {...opts(first[0], first[1], 1), ...ptr}));
  el.dispatchEvent(new MouseEvent('mousedown', {...opts(first[0], first[1], 1), detail: 1}));
  for (let i = 1; i < points.length; i++) {
    const [x, y] = points[i];
    el.dispatchEvent(new PointerEvent('pointermove', {...opts(x, y, 1), ...ptr}));
    el.dispatchEvent(new MouseEvent('mousemove', {...opts(x, y, 1)}));
  }
  const last = points[points.length - 1];
  el.dispatchEvent(new PointerEvent('pointerup', {...opts(last[0], last[1], 0), ...ptr}));
  el.dispatchEvent(new MouseEvent('mouseup', {...opts(last[0], last[1], 0), detail: 1}));
  el.dispatchEvent(new MouseEvent('click', {...opts(last[0], last[1], 0), detail: 1}));
  return true;
}""",
                [[float(x), float(y)] for x, y in points],
            )
        )
    except Exception:
        return False


async def _js_full_click(page: Page, texts: tuple[str, ...]) -> str:
    """派发完整合成指针事件序列（pointerover→down→up→click）。

    抖音页面在 window 捕获阶段吞掉受信任鼠标事件（2026-12 实测：Playwright 点击无异常
    但 document 收不到任何事件），合成事件不受该拦截影响，能触发 React 处理器。
    """
    try:
        return await page.evaluate(
            """(texts) => {
  const fire = (el, cx, cy) => {
    const base = {bubbles: true, cancelable: true, composed: true, view: window, button: 0, clientX: cx, clientY: cy};
    const ptr = {pointerId: 1, pointerType: 'mouse', isPrimary: true};
    try { el.focus(); } catch (e) {}
    el.dispatchEvent(new PointerEvent('pointerover', {...base, ...ptr, buttons: 0}));
    el.dispatchEvent(new PointerEvent('pointerenter', {...base, ...ptr, buttons: 0}));
    el.dispatchEvent(new PointerEvent('pointerdown', {...base, ...ptr, buttons: 1}));
    el.dispatchEvent(new MouseEvent('mousedown', {...base, buttons: 1, detail: 1}));
    el.dispatchEvent(new PointerEvent('pointerup', {...base, ...ptr, buttons: 0}));
    el.dispatchEvent(new MouseEvent('mouseup', {...base, buttons: 0, detail: 1}));
    el.dispatchEvent(new MouseEvent('click', {...base, buttons: 0, detail: 1}));
  };
  for (const text of texts) {
    for (const el of document.querySelectorAll('span,div,button,a')) {
      if (el.childElementCount) continue;
      if ((el.textContent || '').trim() !== text) continue;
      const r = el.getBoundingClientRect();
      if (r.width <= 10 || r.height <= 5) continue;
      fire(el, r.left + r.width / 2, r.top + r.height / 2);
      return text;
    }
  }
  return '';
}""",
            list(texts),
        ) or ""
    except Exception:
        return ""


async def _sms_effect(page: Page) -> str:
    """点击「获取验证码」后读页面反馈：倒计时 / 安全验证 / 频率限制。"""
    try:
        text = await page.evaluate("() => document.body ? document.body.innerText : ''")
    except Exception:
        text = ""
    if any(word in text for word in ("秒后", "重新获取", "重新发送")):
        return "按钮已进入倒计时，短信已发出"
    if any(word in text for word in ("滑块", "拖动", "安全验证", "完成验证")):
        return "出现安全验证，请在画面里拖动滑块完成"
    if any(word in text for word in ("频繁", "稍后再试", "系统繁忙")):
        return "抖音提示操作频繁，请稍后再试"
    return ""


async def _fill_phone(page: Page, phone: str) -> None:
    """切到「验证码登录」页签并把手机号填进输入框（当前可能停在扫码页签）。"""
    try:
        switched = await _js_full_click(page, ("验证码登录", "Use Phone"))
        if not switched:
            tab = page.get_by_text("验证码登录", exact=True).first
            if await tab.is_visible(timeout=800):
                await tab.click(timeout=1_500)
        await asyncio.sleep(0.4)
    except Exception:
        pass
    await _ensure_area_code_cn(page)
    phone_input = page.locator(SMS_PHONE_INPUT).first
    await phone_input.wait_for(state="visible", timeout=5_000)
    await phone_input.click()
    await phone_input.fill(phone)
    try:
        # React 受控输入偶尔吞掉 fill 的值；读回校验，不一致就整段重新插入。
        got = await phone_input.input_value(timeout=2_000)
        if got.replace(" ", "") != phone:
            await phone_input.click()
            await page.keyboard.press("Control+A")
            await page.keyboard.insert_text(phone)
    except Exception:
        pass


async def _fill_code(page: Page, code: str) -> None:
    """把短信验证码填进验证码输入框（找不到输入框时退化为向焦点整段插入）。"""
    target = None
    try:
        loc = page.locator(SMS_CODE_INPUT).first
        if await loc.is_visible(timeout=1_500):
            target = loc
    except Exception:
        target = None
    if target is None:
        await page.keyboard.insert_text(code)
        return
    await target.click()
    await target.fill(code)
    try:
        got = await target.input_value(timeout=2_000)
        if got.replace(" ", "") != code:
            await target.click()
            await page.keyboard.press("Control+A")
            await page.keyboard.insert_text(code)
    except Exception:
        pass


async def _ensure_area_code_cn(page: Page) -> None:
    """海外 IP 会让地区号默认成 +1 之类；新版弹窗允许直接填，统一改成 +86。"""
    try:
        area = page.locator(SMS_AREA_CODE_INPUT).first
        value = await area.input_value(timeout=3_000)
        if value and value.replace(" ", "") in ("+86", "86"):
            return
        await area.click()
        await area.fill("+86")
        await asyncio.sleep(0.3)
        got = await area.input_value(timeout=2_000)
        if got.replace(" ", "") != "+86":
            await area.click()
            await page.keyboard.press("Control+A")
            await page.keyboard.insert_text("+86")
    except Exception:
        pass
