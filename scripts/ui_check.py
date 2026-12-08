"""用 Playwright 打开本地站点并截图，验证 UI 渲染与登录流程。

用法: H:/Python313/python.exe scripts/ui_check.py [base_url] [密码]
截图输出到 data/screenshots/
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

import os
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"C:\Users\xn201\AppData\Local\ms-playwright")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8899"
PW = sys.argv[2] if len(sys.argv) > 2 else "test123456"
OUT = Path(__file__).resolve().parents[1] / "data" / "screenshots"


async def shot(page, name: str, full: bool = True) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.png"
    await page.screenshot(path=str(path), full_page=False, animations="disabled")
    print("shot:", path)


async def main() -> None:
    errors: list[str] = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
        page = await context.new_page()
        page.on("console", lambda msg: errors.append(f"[console:{msg.type}] {msg.text}") if msg.type == "error" else None)
        page.on("pageerror", lambda exc: errors.append(f"[pageerror] {exc}"))

        await page.goto(BASE, wait_until="networkidle")
        await page.wait_for_timeout(600)
        if await page.locator("#auth-form").count():
            await page.fill("#auth-pw", PW)
            await page.click("#auth-form button[type=submit]")
            await page.wait_for_selector("#shell:not(.hidden)", timeout=15000)

        await page.wait_for_timeout(1200)
        await shot(page, "desktop-today")

        # 好友页
        await page.click('#side-nav [data-page="friends"]')
        await page.wait_for_timeout(900)
        await shot(page, "desktop-friends")

        # 设置页
        await page.click('#side-nav [data-page="settings"]')
        await page.wait_for_timeout(900)
        await shot(page, "desktop-settings")

        # 好友编辑弹窗
        await page.click('#side-nav [data-page="friends"]')
        await page.wait_for_timeout(700)
        await page.click("[data-edit-friend]")
        await page.wait_for_timeout(500)
        await shot(page, "desktop-friend-modal")
        await page.keyboard.press("Escape")

        # 手机视口
        mobile = await browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
            locale="zh-CN",
        )
        mpage = await mobile.new_page()
        mpage.on("pageerror", lambda exc: errors.append(f"[mobile:pageerror] {exc}"))
        await mpage.goto(BASE, wait_until="networkidle")
        await mpage.wait_for_timeout(600)
        if await mpage.locator("#auth-form").count():
            await mpage.fill("#auth-pw", PW)
            await mpage.click("#auth-form button[type=submit]")
            await mpage.wait_for_selector("#shell:not(.hidden)", timeout=15000)
        await mpage.wait_for_timeout(1200)
        await shot(mpage, "mobile-today")

        await mpage.click('#tabbar [data-page="friends"]')
        await mpage.wait_for_timeout(800)
        await shot(mpage, "mobile-friends")

        await mpage.click('#tabbar [data-page="settings"]')
        await mpage.wait_for_timeout(800)
        await shot(mpage, "mobile-settings")

        # 好友编辑弹窗（手机 bottom-sheet）
        await mpage.click('#tabbar [data-page="friends"]')
        await mpage.wait_for_timeout(600)
        await mpage.click("[data-edit-friend]")
        await mpage.wait_for_timeout(500)
        await shot(mpage, "mobile-friend-modal")

        await browser.close()

    print("\nJS errors:", len(errors))
    for e in errors[:20]:
        print(" ", e)


if __name__ == "__main__":
    asyncio.run(main())
