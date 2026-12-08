"""端到端冒烟测试：不依赖服务器内部状态，全部走 HTTP API。

用法:
    H:/Python313/python.exe scripts/smoke_test.py [base_url]
默认 base_url = http://127.0.0.1:8899
密码从环境变量 SPARKFIRE_TEST_PW 读取，默认 test123456。
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import time
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8899").rstrip("/")
PW = os.environ.get("SPARKFIRE_TEST_PW", "test123456")

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

PASSED = []
FAILED = []


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASSED if ok else FAILED).append(name)
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))


def call(method: str, path: str, body=None, raw: bytes | None = None, ctype: str | None = None):
    url = BASE + path
    data = raw
    headers = {"X-Spark": "1"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if ctype:
        headers["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=30) as resp:
            content = resp.read()
            return resp.status, content
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def jcall(method: str, path: str, body=None):
    status, content = call(method, path, body)
    try:
        return status, json.loads(content.decode("utf-8"))
    except Exception:
        return status, {"_raw": content[:300].decode("utf-8", "replace")}


def multipart(field: str, filename: str, content: bytes, ctype: str) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = []
    parts.append(f"--{boundary}".encode())
    parts.append(
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"'.encode()
    )
    parts.append(f"Content-Type: {ctype}".encode())
    parts.append(b"")
    parts.append(content)
    parts.append(f"--{boundary}--".encode())
    parts.append(b"")
    return b"\r\n".join(parts), f"multipart/form-data; boundary={boundary}"


def main() -> int:
    # 1. 认证
    status, me = jcall("GET", "/api/me")
    check("GET /api/me", status == 200 and "authed" in me, str(me))
    if me.get("setup_needed"):
        status, data = jcall("POST", "/api/setup", {"password": PW})
        check("POST /api/setup", status == 200, str(data))
    else:
        status, data = jcall("POST", "/api/login", {"password": PW})
        check("POST /api/login", status == 200, str(data))
    status, me = jcall("GET", "/api/me")
    check("已登录", status == 200 and me.get("authed") is True, str(me))

    # 2. 账号
    name = f"冒烟号{uuid.uuid4().hex[:4]}"
    status, acc = jcall("POST", "/api/accounts", {"name": name})
    check("POST /api/accounts", status == 200 and acc.get("account", {}).get("id"), str(acc))
    account_id = acc["account"]["id"]

    # 3. 好友 + 消息
    fname = f"测试好友{uuid.uuid4().hex[:4]}"
    status, fr = jcall("POST", "/api/friends", {"account_id": account_id, "name": fname, "note": "冒烟", "enabled": True})
    check("POST /api/friends", status == 200 and fr.get("id"), str(fr))
    friend_id = fr["id"]

    status, msg = jcall("POST", f"/api/friends/{friend_id}/messages", {"kind": "text", "content": "晚上好，来续个火花！"})
    check("POST text message", status == 200 and msg.get("id"), str(msg))
    status, msg2 = jcall("POST", f"/api/friends/{friend_id}/messages", {"kind": "sticker", "content": "比心"})
    check("POST sticker message", status == 200, str(msg2))
    status, patched = jcall("PATCH", f"/api/messages/{msg['id']}", {"kind": "text", "content": "晚上好呀，续个火花！"})
    check("PATCH message", status == 200, str(patched))

    # 4. 图片上传 + 鉴权读取
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff03000006000557bfabd40000000049454e44ae426082"
    )
    raw, ctype = multipart("file", "dot.png", png, "image/png")
    status, up = call("POST", "/api/upload", raw=raw, ctype=ctype)
    up_data = json.loads(up.decode()) if status == 200 else {}
    check("POST /api/upload", status == 200 and up_data.get("path", "").startswith("uploads/"), str(up_data)[:120])
    if up_data.get("path"):
        fname_img = up_data["path"].split("/")[-1]
        status, img = call("GET", f"/api/files/{fname_img}")
        check("GET /api/files (已登录)", status == 200 and img[:4] == b"\x89PNG", f"status={status}")
        anon = urllib.request.build_opener()
        req_anon = urllib.request.Request(BASE + f"/api/files/{fname_img}")
        try:
            with anon.open(req_anon, timeout=10) as resp_anon:
                status_anon = resp_anon.status
        except urllib.error.HTTPError as exc:
            status_anon = exc.code
        check("GET /api/files (匿名应 401)", status_anon == 401, f"status={status_anon}")
        status, img_msg = jcall("POST", f"/api/friends/{friend_id}/messages", {"kind": "image", "content": up_data["path"]})
        check("POST image message", status == 200, str(img_msg))

    # 5. 概览与状态机字段
    status, ov = jcall("GET", "/api/overview")
    check("GET /api/overview", status == 200 and any(a["id"] == account_id for a in ov.get("accounts", [])), "account missing")
    friend_rows = [f for f in ov.get("friends", []) if f["id"] == friend_id]
    check("概览包含好友", bool(friend_rows) and friend_rows[0]["status"] == "waiting",
          str(friend_rows[0] if friend_rows else None)[:160])

    # 6. 设置
    status, st = jcall("GET", "/api/settings")
    check("GET /api/settings", status == 200 and "settings" in st, str(st)[:120])
    status, st2 = jcall("PATCH", "/api/settings", {"schedule_time": "09:15", "max_attempts": 3})
    check("PATCH /api/settings", status == 200, str(st2)[:160])
    status, st3 = jcall("PATCH", "/api/settings", {"schedule_time": "9am"})
    check("PATCH 非法时间应 422/400", status in (400, 422), f"status={status}")

    # 7. 触发一次运行（无登录态 → 应优雅失败，不崩溃）
    status, run = jcall("POST", "/api/run", {"account_id": account_id})
    check("POST /api/run", status == 200 and run.get("started") is True, str(run))
    deadline = time.time() + 90
    final = None
    while time.time() < deadline:
        time.sleep(3)
        status, state = jcall("GET", "/api/run/state")
        if status == 200 and not state.get("running") and state.get("finished_at"):
            final = state
            break
    check("运行自然结束", final is not None, "timeout")
    if final:
        print("      运行结果:", {k: final.get(k) for k in ("ok", "failed", "skipped", "error")})
        acc_states = final.get("accounts") or {}
        check(
            "未登录被记为账号级失败",
            any(state.get("status") == "failed" and state.get("error") for state in acc_states.values()),
            str(acc_states)[:200],
        )

    status, ov = jcall("GET", "/api/overview")
    row = next((f for f in ov.get("friends", []) if f["id"] == friend_id), None)
    check("未登录发送不误标已续", row is not None and row["status"] == "waiting", str(row)[:200])

    # 8. 历史 + 唯一键（同日不重复）
    status, hist = jcall("GET", "/api/history?days=7")
    check("GET /api/history", status == 200 and "records" in hist, str(hist)[:120])

    # 9. 清理
    status, _ = jcall("DELETE", f"/api/friends/{friend_id}")
    check("DELETE friend", status == 200, f"status={status}")
    status, _ = jcall("DELETE", f"/api/accounts/{account_id}")
    check("DELETE account", status == 200, f"status={status}")

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("失败项:", ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
