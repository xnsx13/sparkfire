"""诊断2：地区号输入框能否直接填值；确认 keyboard.insert_text 存在。"""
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

        print("has insert_text:", hasattr(page.keyboard, "insert_text"), flush=True)
        area = page.locator(AREA_SELECTOR).first
        print("readonly:", await area.get_attribute("readonly"), "value:", await area.input_value(), flush=True)

        # 1) fill 直接填 +86
        try:
            await area.click()
            await area.fill("+86")
            await asyncio.sleep(0.8)
            print("after fill +86:", await area.input_value(), flush=True)
        except Exception as exc:
            print("fill error:", repr(exc)[:200], flush=True)

        # 2) fill 直接填 86
        if (await area.input_value()) != "+86":
            try:
                await area.fill("86")
                await asyncio.sleep(0.8)
                print("after fill 86:", await area.input_value(), flush=True)
            except Exception as exc:
                print("fill86 error:", repr(exc)[:200], flush=True)

        # 3) 键盘输入
        if (await area.input_value()) not in ("+86",):
            try:
                await area.click()
                await page.keyboard.press("Control+A")
                await page.keyboard.insert_text("+86")
                await asyncio.sleep(0.8)
                print("after insert_text +86:", await area.input_value(), flush=True)
            except Exception as exc:
                print("kbd error:", repr(exc)[:200], flush=True)

        await page.screenshot(path="/tmp/area4.jpg", type="jpeg", quality=55)

        # 4) 如果弹出了面板，看看文本与截图
        texts = await page.evaluate(
            """() => {
              const hits = [];
              document.querySelectorAll('span,div,li,p').forEach(el => {
                if (el.childElementCount) return;
                const t = (el.textContent || '').trim();
                if (t && t.length <= 30 && /中国|\\+86/.test(t)) {
                  const r = el.getBoundingClientRect();
                  if (r.width > 0 && r.height > 0) hits.push(t + ' @' + Math.round(r.x) + ',' + Math.round(r.y));
                }
              });
              return hits.slice(0, 15);
            }"""
        )
        print("visible texts:", texts, flush=True)
        await browser.close()


asyncio.run(main())
