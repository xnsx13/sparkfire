"""诊断2：验证键盘输入在服务器 headful Chromium 上是否生效（不发送短信）。"""
import asyncio
import sys

sys.path.insert(0, "/opt/sparkfire")

from engine.browser import DOUYIN_HOME_URL, chromium_launch_args
from engine.login import _wait_home_cookies, SMS_PHONE_INPUT
from engine.selectors import DOUYIN_CHAT_URL


async def main() -> None:
    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(**chromium_launch_args(False))
        context = await browser.new_context(locale="zh-CN", viewport={"width": 1280, "height": 900})
        page = await context.new_page()
        try:
            await page.goto(DOUYIN_HOME_URL, wait_until="commit", timeout=30_000)
            await _wait_home_cookies(context, 12)
            await page.goto(DOUYIN_CHAT_URL, wait_until="domcontentloaded", timeout=45_000)
            phone = page.locator(SMS_PHONE_INPUT).first
            await phone.wait_for(state="visible", timeout=45_000)
            await phone.click()
            await asyncio.sleep(0.5)
            await page.keyboard.type("13800001111", delay=60)
            await asyncio.sleep(1)
            print("after type, input_value:", repr(await phone.input_value()))
            # 再试 fill 方式
            await phone.fill("13900002222")
            await asyncio.sleep(0.5)
            print("after fill, input_value:", repr(await phone.input_value()))
            await page.screenshot(path="/tmp/probe2_type.png")
        finally:
            await context.close()
            await browser.close()


asyncio.run(main())
