"""诊断：登录弹窗的点击/输入回放在服务器上为何不生效。

对比三种方式：page.mouse.click 坐标点击 / locator 点击 / 键盘输入。
"""
import asyncio
import sys

sys.path.insert(0, "/opt/sparkfire")

from engine.browser import DOUYIN_HOME_URL, chromium_launch_args
from engine.login import (
    _wait_home_cookies,
    SMS_PHONE_INPUT,
)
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
            await page.locator(SMS_PHONE_INPUT).first.wait_for(state="visible", timeout=45_000)
            vs = page.viewport_size
            print("viewport:", vs, "dpr:", await page.evaluate("window.devicePixelRatio"))

            tab = page.get_by_text("密码登录", exact=True).first
            box = await tab.bounding_box(timeout=5_000)
            print("密码登录 box:", box)

            # 1) 坐标点击
            if box:
                cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                print("mouse.click at", cx, cy)
                await page.mouse.click(cx, cy)
                await asyncio.sleep(2)
                pwd_visible = False
                for sel in ('input[type="password"]', 'input[placeholder*="密码"]'):
                    try:
                        pwd_visible = await page.locator(sel).first.is_visible()
                    except Exception:
                        pwd_visible = False
                    if pwd_visible:
                        break
                print("after mouse.click, password input visible:", pwd_visible)
                await page.screenshot(path="/tmp/probe_after_mouse.png")

                # 2) locator 点击
                if not pwd_visible:
                    print("locator click 密码登录")
                    await tab.click(timeout=5_000)
                    await asyncio.sleep(2)
                    for sel in ('input[type="password"]', 'input[placeholder*="密码"]'):
                        try:
                            pwd_visible = await page.locator(sel).first.is_visible()
                        except Exception:
                            pwd_visible = False
                        if pwd_visible:
                            break
                    print("after locator click, password input visible:", pwd_visible)
                    await page.screenshot(path="/tmp/probe_after_locator.png")

            # 3) 键盘输入测试（回到验证码页签）
            try:
                await page.get_by_text("验证码登录", exact=True).first.click(timeout=5_000)
            except Exception:
                pass
            await asyncio.sleep(1)
            phone = page.locator(SMS_PHONE_INPUT).first
            await phone.click()
            await page.keyboard.type("1380000", delay=60)
            await asyncio.sleep(1)
            print("typed value:", await phone.input_value())
            await page.screenshot(path="/tmp/probe_after_type.png")
        finally:
            await context.close()
            await browser.close()


asyncio.run(main())
