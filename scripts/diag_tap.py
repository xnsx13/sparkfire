"""诊断3：复刻页面直连的点按路径 —— mouse.click 与 locator click 对比，含等待场景。"""
import asyncio
import sys

sys.path.insert(0, "/opt/sparkfire")

from playwright.async_api import async_playwright

from engine.browser import DOUYIN_HOME_URL, chromium_launch_args
from engine.login import SMS_PHONE_INPUT, _wait_home_cookies
from engine.selectors import DOUYIN_CHAT_URL


async def pwd_visible(page) -> bool:
    try:
        return await page.locator('input[type="password"]').first.is_visible(timeout=800)
    except Exception:
        return False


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
        print("A pwd_visible:", await pwd_visible(page), flush=True)

        # 1) 坐标点按「密码登录」
        await page.mouse.click(876, 332)
        await asyncio.sleep(1.2)
        print("B after mouse.click:", await pwd_visible(page), flush=True)

        # 2) locator 点击「密码登录」
        if not await pwd_visible(page):
            try:
                await page.get_by_text("密码登录", exact=True).first.click(timeout=3000)
                await asyncio.sleep(1.2)
                print("C after locator click:", await pwd_visible(page), flush=True)
            except Exception as exc:
                print("C locator error:", repr(exc)[:160], flush=True)

        # 3) 等 60 秒后再用坐标点回「扫码登录」
        await asyncio.sleep(60)
        await page.mouse.click(456, 332)
        await asyncio.sleep(1.2)
        print("D after idle+click:", await pwd_visible(page), flush=True)

        # 4) 页面是否有遮罩层（全屏元素挡住点击）
        info = await page.evaluate(
            """() => {
              const out = [];
              const els = document.elementsFromPoint(876, 332);
              els.slice(0, 5).forEach(el => out.push(el.tagName + '.' + (el.className || '').toString().slice(0, 60)));
              return out;
            }"""
        )
        print("E elementsFromPoint(876,332):", info, flush=True)

        await page.screenshot(path="/tmp/tap3.jpg", type="jpeg", quality=55)
        await browser.close()


asyncio.run(main())
