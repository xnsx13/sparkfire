"""诊断5：收集页面 JS 错误；用 JS el.click() 测试事件系统是否挂上。"""
import asyncio
import sys

sys.path.insert(0, "/opt/sparkfire")

from playwright.async_api import async_playwright

from engine.browser import DOUYIN_HOME_URL, chromium_launch_args
from engine.login import SMS_PHONE_INPUT, _wait_home_cookies
from engine.selectors import DOUYIN_CHAT_URL

COUNTDOWN_JS = """() => {
  const hits = [];
  document.querySelectorAll('span,div,button,p').forEach(el => {
    if (el.childElementCount) return;
    const t = (el.textContent || '').trim();
    if (/^[0-9]+\s*s/i.test(t) && t.length <= 12) hits.push(t);
  });
  return hits;
}"""

JS_CLICK_GET_CODE = """() => {
  const els = document.querySelectorAll('span,div,button,p,a');
  for (const el of els) {
    if (el.childElementCount) continue;
    const t = (el.textContent || '').trim();
    if (t === '获取验证码') {
      let node = el;
      for (let i = 0; i < 4 && node; i++) {
        node.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, view: window}));
        node = node.parentElement;
      }
      return true;
    }
  }
  return false;
}"""


async def main() -> None:
    errors = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(**chromium_launch_args(headless=False))
        context = await browser.new_context(locale="zh-CN", viewport={"width": 1280, "height": 900})
        page = await context.new_page()
        page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)[:150]))
        page.on("console", lambda m: errors.append("console." + m.type + ": " + m.text[:150]) if m.type in ("error", "warning") else None)
        await page.goto(DOUYIN_HOME_URL, wait_until="commit", timeout=30_000)
        await _wait_home_cookies(context, 12)
        await page.goto(DOUYIN_CHAT_URL, wait_until="domcontentloaded", timeout=45_000)
        await page.locator(SMS_PHONE_INPUT).first.wait_for(state="visible", timeout=45_000)
        await asyncio.sleep(5)

        print("errors(count=%d):" % len(errors), flush=True)
        for e in errors[:10]:
            print("  ", e, flush=True)

        area = page.locator('input[name="web-login-area-code-input"]').first
        await area.click()
        await area.fill("+86")
        phone = page.locator(SMS_PHONE_INPUT).first
        await phone.click()
        await phone.fill("13800001111")
        await asyncio.sleep(0.5)

        ok = await page.evaluate(JS_CLICK_GET_CODE)
        print("js-click dispatched:", ok, flush=True)
        for i in range(8):
            await asyncio.sleep(1)
            hits = await page.evaluate(COUNTDOWN_JS)
            if hits:
                print("countdown after js click:", hits, flush=True)
                break
        else:
            print("still no countdown after js click", flush=True)

        await page.screenshot(path="/tmp/console5.jpg", type="jpeg", quality=55)
        await browser.close()


asyncio.run(main())
