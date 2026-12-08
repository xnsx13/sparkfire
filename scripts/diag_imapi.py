"""诊断：记录 imapi.douyin.com 网络响应的状态码、CORS 头与响应片段。"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from engine.browser import open_private_messages, open_session
from engine.douyin import DouyinChat
from engine.selectors import SEARCH_INPUTS

STATE = Path("/opt/sparkfire/data/accounts/account-1.json")
NAME = "S1Cuy"


def log(*args) -> None:
    print(time.strftime("%H:%M:%S"), *args, flush=True)


async def main() -> None:
    responses: list[dict] = []

    async def on_response(resp):
        if "imapi.douyin.com" not in resp.url:
            return
        record = {"url": resp.url.split("?")[0][:110], "status": resp.status,
                  "method": resp.request.method}
        try:
            headers = await resp.all_headers()
            record["acao"] = headers.get("access-control-allow-origin")
            record["ctype"] = headers.get("content-type")
        except Exception:
            pass
        try:
            body = await resp.text()
            record["body"] = body[:180].replace("\n", " ")
        except Exception as exc:
            record["body"] = f"<unreadable: {exc}>"
        responses.append(record)

    async with open_session(STATE, headless=False) as session:
        page = session.page
        page.on("response", on_response)
        await open_private_messages(page)
        log("page-ready")

        search = None
        for sel in SEARCH_INPUTS:
            loc = page.locator(sel).first
            try:
                if await loc.count() and await loc.is_visible():
                    search = loc
                    break
            except Exception:
                continue
        if search is not None:
            await search.click()
            await search.fill("")
            await search.fill(NAME)
            await page.wait_for_timeout(2500)
            chat = DouyinChat(page, timeout_ms=15000)
            result = await chat._search_result(NAME)
            log("result", result is not None)
            if result is not None:
                await result.click(force=True)
                await page.wait_for_timeout(8000)
        log("IMAPI_RESPONSES", json.dumps(responses[-12:], ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
