"""诊断：复刻 runner 打开好友会话的完整流程，逐秒观测页面状态。不发送消息。"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

from engine.browser import open_private_messages, open_session, verify_login
from engine.douyin import DouyinChat, PageOperationError
from engine.selectors import MESSAGE_INPUTS, SEARCH_INPUTS

STATE = Path("/opt/sparkfire/data/accounts/account-1.json")
NAME = sys.argv[1] if len(sys.argv) > 1 else "S1Cuy"


def log(*args) -> None:
    print(time.strftime("%H:%M:%S"), *args, flush=True)


PROBE_JS = """() => {
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const headers = [];
  document.querySelectorAll('[class*="RightPanelHeader"]').forEach((el, i) => {
    if (i < 6) headers.push({cls: String(el.className).slice(0, 90), vis: vis(el),
      text: (el.innerText || '').trim().slice(0, 40)});
  });
  const inputs = [];
  document.querySelectorAll('[contenteditable="true"], textarea').forEach((el, i) => {
    if (i < 8) { const r = el.getBoundingClientRect();
      inputs.push({ph: el.getAttribute('placeholder'), w: Math.round(r.width), h: Math.round(r.height), vis: vis(el)}); }
  });
  const searchPanel = [];
  document.querySelectorAll('[class*="SearchPanel"]').forEach((el, i) => {
    if (i < 6) searchPanel.push(String(el.className).slice(0, 90));
  });
  return {headers, inputs, searchPanel};
}"""


async def probe(page, label: str) -> None:
    try:
        data = await page.evaluate(PROBE_JS)
        log(label, json.dumps(data, ensure_ascii=False))
    except Exception as exc:
        log(label, "probe-error", repr(exc))


async def main() -> None:
    async with open_session(STATE, headless=False) as session:
        page = session.page
        await open_private_messages(page)
        log("private-messages-opened")
        await verify_login(page, timeout_ms=3000)
        log("verify-login-ok")

        chat = DouyinChat(page, timeout_ms=15000)
        search = None
        found = ""
        for sel in SEARCH_INPUTS:
            loc = page.locator(sel).first
            try:
                if await loc.count() and await loc.is_visible():
                    search = loc
                    found = sel
                    break
            except Exception:
                continue
        log("search-selector", found)
        if search is None:
            return
        await search.click()
        await search.fill("")
        await search.fill(NAME)
        await page.wait_for_timeout(2500)

        result = await chat._search_result(NAME)
        log("search-result-found", result is not None)
        await page.screenshot(path="/tmp/diag_open_before_click.png")
        if result is None:
            return

        await result.click(force=True)
        log("clicked")
        for second in range(1, 21):
            await page.wait_for_timeout(1000)
            await probe(page, f"t+{second}s")
            if second == 3:
                await page.screenshot(path="/tmp/diag_open_3s.png")
            if second == 10:
                await page.screenshot(path="/tmp/diag_open_10s.png")
        await page.screenshot(path="/tmp/diag_open_end.png")

        try:
            await chat._confirm_opened(NAME, timeout_ms=3000)
            log("confirm-opened-OK")
        except PageOperationError as exc:
            log("confirm-opened-FAILED", str(exc))


if __name__ == "__main__":
    asyncio.run(main())
