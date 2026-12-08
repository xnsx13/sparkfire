"""诊断：点击「发消息」无效时的恢复路径测试（取消搜索→点会话行 / 刷新页面重试）。"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

from engine.browser import open_private_messages, open_session
from engine.douyin import DouyinChat
from engine.selectors import SEARCH_INPUTS

STATE = Path("/opt/sparkfire/data/accounts/account-1.json")
NAME = sys.argv[1] if len(sys.argv) > 1 else "S1Cuy"


def log(*args) -> None:
    print(time.strftime("%H:%M:%S"), *args, flush=True)


STATE_JS = """() => {
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const header = document.querySelector('[class*="RightPanelHeader"]');
  const composer = [...document.querySelectorAll('[contenteditable="true"], textarea')].some(e => vis(e));
  const searchPanel = !!document.querySelector('[class*="SearchPanel"]');
  return {opened: !!header && vis(header), header: header ? (header.innerText || '').trim().slice(0, 40) : null,
          composer, searchPanel};
}"""


async def wait_opened(page, seconds: int):
    data = {}
    for _ in range(seconds):
        await page.wait_for_timeout(1000)
        data = await page.evaluate(STATE_JS)
        if data.get("opened") and data.get("composer"):
            return data
    return data


async def search_and_click(page, chat: DouyinChat) -> bool:
    search = None
    for sel in SEARCH_INPUTS:
        loc = page.locator(sel).first
        try:
            if await loc.count() and await loc.is_visible():
                search = loc
                break
        except Exception:
            continue
    if search is None:
        log("no-search-input")
        return False
    await search.click()
    await search.fill("")
    await search.fill(NAME)
    await page.wait_for_timeout(2500)
    result = await chat._search_result(NAME)
    if result is None:
        log("no-search-result")
        return False
    await result.click(force=True)
    data = await wait_opened(page, 12)
    log("after-search-click", json.dumps(data, ensure_ascii=False))
    return bool(data.get("opened") and data.get("composer"))


async def click_conversation_row(page) -> bool:
    rows = page.locator('[class*="conversationConversationItem"]')
    titles = ('[class*="conversationConversationItemtitle"]', '[class*="ConversationItemTitle"]')
    for index in range(await rows.count()):
        row = rows.nth(index)
        try:
            if not await row.is_visible():
                continue
        except Exception:
            continue
        for sel in titles:
            title = row.locator(sel).first
            try:
                if await title.count() and (await title.inner_text(timeout=500)).strip() == NAME:
                    await row.click(force=True)
                    data = await wait_opened(page, 10)
                    log("after-row-click", json.dumps(data, ensure_ascii=False))
                    return bool(data.get("opened") and data.get("composer"))
            except Exception:
                continue
    log("no-conversation-row")
    return False


async def main() -> None:
    async with open_session(STATE, headless=False) as session:
        page = session.page
        await open_private_messages(page)
        chat = DouyinChat(page, timeout_ms=15000)
        log("page-ready")
        await page.screenshot(path="/tmp/diag2_start.png")

        if await search_and_click(page, chat):
            log("RESULT search-click-ok")
            return

        log("search-click-ineffective, cancel search then click conversation row")
        cancel = page.get_by_text("取消", exact=True).first
        if await cancel.count() and await cancel.is_visible():
            await cancel.click()
            await page.wait_for_timeout(1500)
            await page.screenshot(path="/tmp/diag2_cancelled.png")
            if await click_conversation_row(page):
                log("RESULT cancel-row-ok")
                return

        log("row-route-failed, reload and retry search")
        await page.reload(wait_until="domcontentloaded", timeout=45000)
        for _ in range(15):
            await page.wait_for_timeout(1000)
            ready = await page.locator(SEARCH_INPUTS[0]).first.count()
            if ready:
                break
        await page.wait_for_timeout(2000)
        if await search_and_click(page, chat):
            log("RESULT reload-search-ok")
            return
        await page.screenshot(path="/tmp/diag2_final_fail.png")
        log("RESULT all-routes-failed")


if __name__ == "__main__":
    asyncio.run(main())
