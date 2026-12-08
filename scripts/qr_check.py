"""扫码登录链路验证：启动无头登录 → 轮询状态 → 保存二维码截图。

用法: H:/Python313/python.exe scripts/qr_check.py [account_id] [base_url]
只在本地测试时使用；验证完会取消登录。
"""
from __future__ import annotations

import http.cookiejar
import json
import sys
import time
import urllib.request

ACC = int(sys.argv[1]) if len(sys.argv) > 1 else 1
BASE = sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8899"
PW = "test123456"

jar = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def call(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"X-Spark": "1", "Content-Type": "application/json"},
    )
    with op.open(req, timeout=60) as r:
        return r.status, r.read()


call("POST", "/api/login", {"password": PW})
status, body = call("POST", f"/api/accounts/{ACC}/login/start")
print("start:", status, body.decode())

for i in range(60):
    time.sleep(2)
    status, body = call("GET", f"/api/accounts/{ACC}/login/state")
    state = json.loads(body)
    print(f"t+{(i+1)*2:>3}s:", state.get("status"), "-", (state.get("message") or "")[:80])
    if state.get("has_qr"):
        status, png = call("GET", f"/api/accounts/{ACC}/login/qr.png")
        with open("data/screenshots/login-qr.png", "wb") as fh:
            fh.write(png)
        print("QR saved:", len(png), "bytes, magic:", png[:8].hex())
        break
    if state.get("status") in ("error", "cancelled"):
        print("login failed early")
        break

call("POST", f"/api/accounts/{ACC}/login/cancel")
print("cancelled.")
