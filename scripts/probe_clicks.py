"""对照探针：验证抖音页面鼠标点击是否被 navigator.webdriver 反自动化拦截。

用法（服务器 spark 用户 + xvfb）：
  xvfb-run -a venv/bin/python scripts/probe_clicks.py            # 普通启动
  xvfb-run -a venv/bin/python scripts/probe_clicks.py --stealth  # 隐藏自动化特征
输出：webdriver 值、按钮坐标、点击后 document 收到的事件序列、截图路径。
"""
import asyncio
import sys

from playwright.async_api import async_playwright

STEALTH_JS = """
Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => undefined });
window.chrome = window.chrome || { runtime: {} };
"""

QR_TEXTS = ("扫码登录", "Scan to Log In")
SEND_TEXTS = ("获取验证码", "Send code")


async def main() -> None:
    stealth = "--stealth" in sys.argv
    async with async_playwright() as p:
        args = ["--no-sandbox", "--disable-dev-shm-usage"]
        kwargs = {"headless": False, "args": args}
        if stealth:
            args.append("--disable-blink-features=AutomationControlled")
            kwargs["ignore_default_args"] = ["--enable-automation"]
        browser = await p.chromium.launch(**kwargs)
        context = await browser.new_context(
            locale="zh-CN", viewport={"width": 1280, "height": 800}
        )
        if stealth:
            await context.add_init_script(STEALTH_JS)
        page = await context.new_page()
        await page.goto("https://www.douyin.com/", wait_until="domcontentloaded", timeout=60000)
        deadline = asyncio.get_event_loop().time() + 20
        while asyncio.get_event_loop().time() < deadline:
            cookies = await context.cookies("https://www.douyin.com/")
            if any(c.get("name") == "ttwid" for c in cookies):
                break
            await asyncio.sleep(1)
        print("webdriver:", await page.evaluate("() => navigator.webdriver"))
        await page.goto("https://www.douyin.com/chat", wait_until="domcontentloaded", timeout=60000)
        visible = False
        for _ in range(40):
            for text in QR_TEXTS:
                try:
                    if await page.get_by_text(text, exact=True).first.is_visible():
                        visible = True
                        break
                except Exception:
                    pass
            if visible:
                break
            await asyncio.sleep(1)
        print("login_modal:", visible)
        await page.evaluate(
            """() => {
  window.__ev = [];
  for (const type of ['pointerdown', 'mousedown', 'mouseup', 'click']) {
    document.addEventListener(type, (e) => window.__ev.push(type + ':' + (e.target && e.target.tagName)), true);
  }
}"""
        )
        box = await page.evaluate(
            """(texts) => {
  for (const text of texts) {
    for (const el of document.querySelectorAll('span,div,button,a')) {
      if (el.childElementCount) continue;
      if ((el.textContent || '').trim() !== text) continue;
      const r = el.getBoundingClientRect();
      if (r.width > 10 && r.height > 5 && r.top >= 0 && r.bottom <= innerHeight) {
        return { text: text, x: r.left + r.width / 2, y: r.top + r.height / 2 };
      }
    }
  }
  return null;
}""",
            list(SEND_TEXTS),
        )
        print("box:", box)
        if box:
            await page.mouse.click(box["x"], box["y"])
            await asyncio.sleep(1.2)
        print("events:", await page.evaluate("() => window.__ev"))
        try:
            await page.screenshot(path="/tmp/probe-click.jpg", type="jpeg", quality=45)
            print("screenshot: /tmp/probe-click.jpg")
        except Exception as error:
            print("screenshot failed:", error)
        await browser.close()


asyncio.run(main())
