"""诊断：登录弹窗地区号下拉。点击 +1 区域后抓图，再尝试输入 86 搜索。"""
import asyncio
import sys

sys.path.insert(0, "/opt/sparkfire")

from playwright.async_api import async_playwright

from engine.browser import DOUYIN_HOME_URL, chromium_launch_args
from engine.login import SMS_PHONE_INPUT, _wait_home_cookies
from engine.selectors import DOUYIN_CHAT_URL

AREA_SELECTOR = 'input[name="web-login-area-code-input"]'


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch(**chromium_launch_args(headless=False))
        context = await browser.new_context(locale="zh-CN", viewport={"width": 1280, "height": 900})
        page = await context.new_page()
        await page.goto(DOUYIN_HOME_URL, wait_until="commit", timeout=30_000)
        await _wait_home_cookies(context, 12)
        await page.goto(DOUYIN_CHAT_URL, wait_until="domcontentloaded", timeout=45_000)
        await page.locator(SMS_PHONE_INPUT).first.wait_for(state="visible", timeout=45_000)
        await asyncio.sleep(3)

        area = page.locator(AREA_SELECTOR).first
        box = await area.bounding_box()
        print("area box:", box, flush=True)
        if not box:
            print("NO-AREA-BOX", flush=True)
            await browser.close()
            return

        # 1) 坐标点击（与页面直连回放完全相同的原语）
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        print("click at", cx, cy, flush=True)
        await page.mouse.click(cx, cy, delay=120)
        await asyncio.sleep(1.2)
        await page.screenshot(path="/tmp/area1.jpg", type="jpeg", quality=55)
        print("area value after click:", await area.input_value(), flush=True)

        # 2) 看看是否有面板/选项出现
        texts = await page.evaluate(
            """() => {
              const hits = [];
              document.querySelectorAll('span,div,li,p').forEach(el => {
                if (el.childElementCount) return;
                const t = (el.textContent || '').trim();
                if (t && t.length <= 30 && /中国|\\+86|地区|搜索/.test(t)) {
                  const r = el.getBoundingClientRect();
                  if (r.width > 0 && r.height > 0) hits.push(t + ' @' + Math.round(r.x) + ',' + Math.round(r.y));
                }
              });
              return hits.slice(0, 30);
            }"""
        )
        print("panel texts:", texts, flush=True)

        # 3) 面板里可能有搜索框，试输入 86
        try:
            await page.keyboard.insertText("86")
            await asyncio.sleep(1.0)
            await page.screenshot(path="/tmp/area2.jpg", type="jpeg", quality=55)
        except Exception as exc:
            print("type error:", exc, flush=True)

        # 4) 找「中国」选项并点击
        try:
            opt = page.get_by_text("中国", exact=False).first
            b = await opt.bounding_box(timeout=2_000)
            print("china option box:", b, flush=True)
            if b:
                await page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, delay=80)
                await asyncio.sleep(1.0)
                print("area value after option:", await area.input_value(), flush=True)
                await page.screenshot(path="/tmp/area3.jpg", type="jpeg", quality=55)
        except Exception as exc:
            print("option error:", exc, flush=True)

        await browser.close()


asyncio.run(main())
