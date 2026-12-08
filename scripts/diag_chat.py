"""诊断：搜索目标好友、点击「发消息」，dump 页面结构并截图。不发送任何消息。"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from engine.browser import open_session, open_private_messages
from engine.douyin import DouyinChat
from engine.selectors import CHAT_PANEL_MARKERS, MESSAGE_INPUTS, SEARCH_INPUTS

STATE = Path("/opt/sparkfire/data/accounts/account-1.json")
NAME = sys.argv[1] if len(sys.argv) > 1 else "S1Cuy"

DUMP_JS = """() => {
  const vis = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const out = {search_items: [], conv_rows: [], inputs: []};
  document.querySelectorAll('[class*="SearchPanelitembox"], [class*="SearchPanelitem-box"], [class*="SearchPanelitem_box"]').forEach((el, i) => {
    if (i > 40) return;
    const nameEl = el.querySelector('[class*="SearchPanelitemtitle"],[class*="SearchPanelitemTitle"],[class*="SearchPanelitemname"],[class*="SearchPanelitemName"]');
    const btn = el.querySelector('[class*="SearchPanelitemchat_btn"]');
    out.search_items.push({name: nameEl ? nameEl.textContent.trim().slice(0, 60) : null, visible: vis(el), btn: !!btn && vis(btn)});
  });
  document.querySelectorAll('[data-e2e="conversation-item"], [class*="conversationConversationItem"]').forEach((el, i) => {
    if (i > 40) return;
    const t = el.querySelector('[class*="conversationConversationItemtitle"]');
    out.conv_rows.push({title: t ? t.textContent.trim().slice(0, 60) : null, visible: vis(el)});
  });
  document.querySelectorAll('input,textarea,[contenteditable="true"]').forEach((el, i) => {
    if (i > 20) return;
    const r = el.getBoundingClientRect();
    out.inputs.push({tag: el.tagName.toLowerCase(), ph: el.getAttribute('placeholder'),
      ce: el.getAttribute('contenteditable'), w: Math.round(r.width), h: Math.round(r.height), vis: vis(el)});
  });
  return out;
}"""


async def main() -> None:
    async with open_session(STATE, headless=False) as session:
        page = session.page
        await open_private_messages(page)
        search = None
        for sel in SEARCH_INPUTS:
            loc = page.locator(sel).first
            try:
                if await loc.count() and await loc.is_visible():
                    search = loc
                    print("SEARCH_SELECTOR", sel, flush=True)
                    break
            except Exception:
                continue
        if search is None:
            print("NO_SEARCH_INPUT", flush=True)
            return
        await search.click()
        await search.fill("")
        await search.fill(NAME)
        await page.wait_for_timeout(2500)
        data = await page.evaluate(DUMP_JS)
        print("SEARCH_ITEMS", json.dumps([d for d in data["search_items"] if d["name"]], ensure_ascii=False), flush=True)
        print("CONV_ROWS", json.dumps([d for d in data["conv_rows"] if d["title"]], ensure_ascii=False), flush=True)
        await page.screenshot(path="/tmp/diag_search.png")

        chat = DouyinChat(page)
        result = await chat._search_result(NAME)
        print("RESULT_FOUND", result is not None, flush=True)
        if result is not None:
            await result.click(force=True)
            await page.wait_for_timeout(4000)
            data2 = await page.evaluate(DUMP_JS)
            print("AFTER_CLICK_INPUTS", json.dumps(data2["inputs"], ensure_ascii=False), flush=True)
            composers = []
            for sel in MESSAGE_INPUTS:
                loc = page.locator(sel).first
                try:
                    count = await loc.count()
                    composers.append([sel, count, bool(count and await loc.is_visible())])
                except Exception:
                    composers.append([sel, "err"])
            print("COMPOSERS", json.dumps(composers, ensure_ascii=False), flush=True)
            headers = []
            for sel in CHAT_PANEL_MARKERS[:3]:
                loc = page.locator(sel).first
                try:
                    count = await loc.count()
                    text = (await loc.inner_text(timeout=500))[:60] if count else None
                    headers.append([sel, count, text])
                except Exception:
                    headers.append([sel, "err"])
            print("HEADERS", json.dumps(headers, ensure_ascii=False), flush=True)
            await page.screenshot(path="/tmp/diag_after_click.png")


if __name__ == "__main__":
    asyncio.run(main())
