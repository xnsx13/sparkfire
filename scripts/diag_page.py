"""诊断：抓取私信页加载时的控制台错误、失败请求与页面状态。"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from engine.browser import open_session
from engine.selectors import SEARCH_INPUTS

STATE = Path("/opt/sparkfire/data/accounts/account-1.json")


def log(*args) -> None:
    print(time.strftime("%H:%M:%S"), *args, flush=True)


async def main() -> None:
    async with open_session(STATE, headless=False) as session:
        page = session.page
        failures: list[str] = []
        console: list[str] = []
        page.on("requestfailed", lambda req: failures.append(
            f"{req.resource_type} {req.url.split('?')[0][:120]} :: {req.failure}" if req.failure else req.url[:120]
        ))
        page.on("console", lambda msg: console.append(f"{msg.type}: {msg.text[:160]}") if msg.type in ("error", "warning") else None)

        await page.goto("https://www.douyin.com/chat", wait_until="domcontentloaded", timeout=45000)
        for _ in range(15):
            await page.wait_for_timeout(1000)
            count = await page.locator(SEARCH_INPUTS[0]).first.count()
            if count:
                break
        await page.wait_for_timeout(4000)

        state = await page.evaluate("""() => {
          const vis = el => { if (!el) return false; const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
            return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
          const inputs = [...document.querySelectorAll('input')].map(el => ({
            ph: el.getAttribute('placeholder'), vis: vis(el),
            w: Math.round(el.getBoundingClientRect().width), h: Math.round(el.getBoundingClientRect().height)}));
          const iframes = [...document.querySelectorAll('iframe')].map(el => ({src: (el.src || '').slice(0, 120), vis: vis(el)}));
          const bodyText = (document.body.innerText || '').replace(/\\s+/g, ' ').slice(0, 200);
          return {title: document.title, inputs, iframes, bodyText, ready: document.readyState};
        }""")
        log("STATE", json.dumps(state, ensure_ascii=False))
        log("REQUEST_FAILURES", json.dumps(failures[:30], ensure_ascii=False))
        log("CONSOLE", json.dumps(console[-20:], ensure_ascii=False))
        await page.screenshot(path="/tmp/diag3_page.png", full_page=False)


if __name__ == "__main__":
    asyncio.run(main())
