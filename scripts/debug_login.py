"""调试抖音登录页：截图 + 枚举二维码候选元素。仅本地调试用。"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from playwright.async_api import async_playwright

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"C:\Users\xn201\AppData\Local\ms-playwright")

OUT = Path(__file__).resolve().parents[1] / "data" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

DUMP_JS = """() => {
  const info = (el) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return {
      tag: el.tagName.toLowerCase(),
      cls: (el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className) || '',
      src: (el.getAttribute('src') || '').slice(0, 120),
      w: Math.round(r.width), h: Math.round(r.height),
      x: Math.round(r.x), y: Math.round(r.y),
      display: cs.display, visibility: cs.visibility, opacity: cs.opacity,
    };
  };
  const qrLike = [...document.querySelectorAll('img, canvas, [class*="qr" i], [class*="code" i]')]
    .slice(0, 80).map(info);
  const dialogs = [...document.querySelectorAll('[role="dialog"], [class*="login" i], [class*="Login"]')]
    .slice(0, 40).map(info);
  return { qrLike, dialogs, url: location.href, title: document.title };
}"""


async def main() -> None:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(locale="zh-CN", viewport={"width": 1280, "height": 900})
        page = await context.new_page()
        await page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=45_000)
        await page.wait_for_timeout(4000)
        await page.screenshot(path=str(OUT / "debug-home.png"))

        login = page.get_by_text("登录", exact=True)
        print("login count:", await login.count())
        if await login.count():
            try:
                await login.first.click(timeout=8_000)
            except Exception as exc:
                print("click login fail:", exc)
        await page.wait_for_timeout(3500)
        await page.screenshot(path=str(OUT / "debug-after-login.png"))

        qr_login = page.get_by_text("扫码登录", exact=True)
        print("扫码登录 count:", await qr_login.count())
        if await qr_login.count():
            try:
                await qr_login.first.click(timeout=5_000)
            except Exception as exc:
                print("click qr tab fail:", exc)
        await page.wait_for_timeout(2500)
        await page.screenshot(path=str(OUT / "debug-after-qr-tab.png"))

        data = await page.evaluate(DUMP_JS)
        print(json.dumps(data, ensure_ascii=False, indent=1)[:6000])

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
