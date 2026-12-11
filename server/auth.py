"""访问认证：密码（PBKDF2）+ 签名会话 Cookie + 登录限流。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from fastapi import HTTPException, Request

from server import db

SESSION_COOKIE = "spark_session"
SESSION_TTL_SECONDS = 30 * 24 * 3600
PBKDF2_ITERATIONS = 300_000

_SECRET_PATH = db.DATA_DIR / "secret.key"

# 手机本地版（App 内）通过环境变量开启：本机回环访问面板免密，局域网 / 公网访问仍需密码。
LOCAL_TRUST = os.environ.get("SPARKFIRE_LOCAL_TRUST") == "1"
_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}


def _secret() -> bytes:
    if not _SECRET_PATH.exists():
        _SECRET_PATH.write_bytes(secrets.token_bytes(32))
    return _SECRET_PATH.read_bytes()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), _unb64(salt_b64), int(iterations)
        )
        return hmac.compare_digest(digest, _unb64(digest_b64))
    except Exception:
        return False


def password_is_set(conn) -> bool:
    return bool(db.get_setting(conn, "password_hash"))


def issue_session_token() -> str:
    payload = _b64(json.dumps({"exp": int(time.time()) + SESSION_TTL_SECONDS}).encode("utf-8"))
    signature = _b64(hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def verify_session_token(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    payload, signature = token.rsplit(".", 1)
    expected = _b64(hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(signature, expected):
        return False
    try:
        data = json.loads(_unb64(payload))
        return int(data.get("exp", 0)) > time.time()
    except Exception:
        return False


def is_local_request(request: Request) -> bool:
    """仅在手机本地版生效：请求来自本机回环（App 内 WebView）即视为已登录。"""
    if not LOCAL_TRUST:
        return False
    client = request.client
    host = (client.host if client else "") or ""
    return host in _LOOPBACK_HOSTS or host.startswith("127.")


def is_authed(request: Request) -> bool:
    if is_local_request(request):
        return True
    return verify_session_token(request.cookies.get(SESSION_COOKIE))


def require_auth(request: Request) -> None:
    if not is_authed(request):
        raise HTTPException(status_code=401, detail="未登录或会话已过期")
    # 简单 CSRF 防护：写操作必须带自定义头（跨站表单无法附带）。
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-spark") != "1":
        raise HTTPException(status_code=403, detail="缺少请求标识")


class LoginLimiter:
    def __init__(self, max_attempts: int = 10, window_seconds: int = 600) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.time()
        records = [stamp for stamp in self._attempts.get(key, []) if now - stamp < self.window_seconds]
        self._attempts[key] = records
        return len(records) < self.max_attempts

    def record_failure(self, key: str) -> None:
        self._attempts.setdefault(key, []).append(time.time())

    def reset(self, key: str) -> None:
        self._attempts.pop(key, None)


def state_file_path(name: str | None) -> Path | None:
    if not name:
        return None
    return db.ACCOUNTS_DIR / name
