"""诊断4：新版弹窗里「获取验证码」能否被引擎点击（倒计时出现与否）。"""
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
    if (/^\d+\s*s/i.test(t) && t.length <= 12) hits.push(t);
  });
  return hits;
}"""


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

        area = page.locator('input[name="web-login-area-code-input"]').first
        await area.click()
        await area.fill("+86")
        phone = page.locator(SMS_PHONE_INPUT).first
        await phone.click()
        await phone.fill("13800001111")
        await asyncio.sleep(0.5)
        print("area:", await area.input_value(), "phone:", await phone.input_value(), flush=True)

        try:
            btn = page.get_by_text("获取验证码", exact=True).first
            print("btn count:", await page.get_by_text("获取验证码", exact=True).count(), flush=True)
            await btn.click(timeout=6000)
            print("clicked 获取验证码", flush=True)
        except Exception as exc:
            print("click error:", repr(exc)[:200], flush=True)

        for i in range(6):
            await asyncio.sleep(1)
            hits = await page.evaluate(COUNTDOWN_JS)
            if hits:
                print("countdown:", hits, flush=True)
                break
        else:
            print("no countdown seen", flush=True)

        await page.screenshot(path="/tmp/sms4.jpg", type="jpeg", quality=55)
        await browser.close()


asyncio.run(main())
