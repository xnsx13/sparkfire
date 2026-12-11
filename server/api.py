"""火花管家 Web 服务：FastAPI API + 静态前端。"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import logging.handlers
import math
import os
import re
import socket
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import qrcode
from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from zoneinfo import ZoneInfo

import server.db as db
import server.ddns as ddns
import server.store as store
from engine.browser import AuthenticationError, RiskControlError, normalize_cookie_list, open_private_messages, open_session, save_storage_state
from engine.login import interactive_login_view
from server import auth
from server.auth import LoginLimiter, SESSION_COOKIE, require_auth
from server.runner import RunBusy, SparkRunner, sticker_names
from server.scheduler import AutoScheduler, schedule_info

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
LOGGER = logging.getLogger("sparkfire")

runner = SparkRunner()
scheduler = AutoScheduler(runner)
login_limiter = LoginLimiter()

# account_id -> {"status", "message", "qr"(b64), "qr_at", "mode", "started_at"}
LOGIN_STATE: dict[int, dict] = {}
LOGIN_TASKS: dict[int, asyncio.Task] = {}
# 登录进行中时，网页端转发的点击/拖动/键盘/手机号命令经此队列送进引擎协程
VIEW_QUEUES: dict[int, "asyncio.Queue[tuple[str, str]]"] = {}

ALLOWED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def _setup_logging() -> None:
    import sys

    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    file_handler = logging.handlers.RotatingFileHandler(
        db.LOGS_DIR / "app.log", maxBytes=4 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    root.addHandler(stream)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    _setup_logging()
    scheduler.start()
    ddns.start()
    LOGGER.info("火花管家已启动，数据目录 %s", db.DATA_DIR)
    yield
    await ddns.stop()
    await scheduler.stop()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
protected = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


# --------------------------------------------------------------------------
# 请求模型
# --------------------------------------------------------------------------

class SetupPayload(BaseModel):
    password: str = Field(min_length=6, max_length=128)


class LoginPayload(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class PasswordPayload(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=128)


class AccountPayload(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class AccountPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    enabled: bool | None = None


class FriendPayload(BaseModel):
    account_id: int
    name: str = Field(min_length=1, max_length=60)
    note: str = Field(default="", max_length=200)
    enabled: bool = True


class FriendPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    note: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None


class MessagePayload(BaseModel):
    kind: Literal["text", "sticker", "image"]
    content: str = Field(min_length=1, max_length=1000)


class RunPayload(BaseModel):
    account_id: int | None = None
    friend_id: int | None = None
    force: bool = False


class ViewInputPayload(BaseModel):
    kind: Literal["tap", "drag", "text", "enter", "phone"]
    x: float | None = None
    y: float | None = None
    points: list[list[float]] | None = None
    text: str | None = Field(default=None, max_length=200)


class SmsSendPayload(BaseModel):
    phone: str = Field(min_length=11, max_length=11)


class SmsVerifyPayload(BaseModel):
    code: str = Field(min_length=4, max_length=8)


class SettingsPayload(BaseModel):
    auto_enabled: bool | None = None
    schedule_time: str | None = None
    cutoff_time: str | None = None
    min_interval: float | None = None
    max_interval: float | None = None
    max_attempts: int | None = None
    retry_backoff_minutes: int | None = None
    show_browser: bool | None = None
    bionic_enabled: bool | None = None
    radar_enabled: bool | None = None
    ddns_enabled: bool | None = None
    ddns_zone: str | None = Field(default=None, max_length=253)
    ddns_domain: str | None = Field(default=None, max_length=253)
    ddns_token: str | None = Field(default=None, max_length=200)


# --------------------------------------------------------------------------
# 公共端点：初始化 / 登录
# --------------------------------------------------------------------------

@app.get("/api/me")
def me(request: Request) -> dict:
    if auth.is_local_request(request):
        return {"authed": True, "setup_needed": False, "local": True}
    conn = db.connect()
    try:
        return {
            "authed": auth.is_authed(request),
            "setup_needed": not auth.password_is_set(conn),
        }
    finally:
        conn.close()


@app.post("/api/setup")
def setup(payload: SetupPayload, request: Request, response: Response) -> dict:
    # 手机本地版：首次设密只能在本机完成，避免公网访客抢先设定密码。
    if auth.LOCAL_TRUST and not auth.is_local_request(request):
        raise HTTPException(status_code=403, detail="请先在手机 App 内的「设置 → 安全」里设置访问密码")
    conn = db.connect()
    try:
        if auth.password_is_set(conn):
            raise HTTPException(status_code=409, detail="访问密码已设置")
        db.set_setting(conn, "password_hash", auth.hash_password(payload.password))
        _set_session_cookie(request, response, auth.issue_session_token())
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/login")
def login(payload: LoginPayload, request: Request, response: Response) -> dict:
    client = _client_key(request)
    if not login_limiter.allow(client):
        raise HTTPException(status_code=429, detail="尝试次数过多，请 10 分钟后再试")
    conn = db.connect()
    try:
        stored = db.get_setting(conn, "password_hash")
        admin = db.get_setting(conn, "admin_password_hash")
        if auth.LOCAL_TRUST and not stored and not admin:
            raise HTTPException(status_code=403, detail="尚未设置访问密码：请先在手机 App 内的「设置 → 安全」里设置")
        normal_ok = bool(stored) and auth.verify_password(payload.password, stored)
        admin_ok = bool(admin) and auth.verify_password(payload.password, admin)
        if not (normal_ok or admin_ok):
            login_limiter.record_failure(client)
            raise HTTPException(status_code=401, detail="密码错误")
        login_limiter.reset(client)
        _set_session_cookie(request, response, auth.issue_session_token())
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


def _set_session_cookie(request: Request, response: Response, token: str) -> None:
    secure = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=auth.SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )


def _client_key(request: Request) -> str:
    return request.headers.get("cf-connecting-ip") or (
        request.client.host if request.client else "unknown"
    )


# --------------------------------------------------------------------------
# 总览
# --------------------------------------------------------------------------

@protected.get("/overview")
def overview(account_id: int | None = None) -> dict:
    conn = db.connect()
    try:
        settings = db.settings_dict(conn)
        tz = settings.get("timezone", "Asia/Shanghai")
        day = db.today_str(tz)
        accounts = conn.execute("SELECT * FROM accounts ORDER BY id").fetchall()
        friend_rows = conn.execute(
            """
            SELECT f.*, a.name AS account_name, a.enabled AS account_enabled,
                   (SELECT COUNT(*) FROM messages m
                     WHERE m.friend_id = f.id AND COALESCE(m.content, '') <> '') AS message_count
            FROM friends f JOIN accounts a ON a.id = f.account_id
            ORDER BY a.id, f.id
            """
        ).fetchall()

        streak_by_account = {row["id"]: store.streaks(conn, row["id"], tz) for row in accounts}
        rows_by_account = {row["id"]: store.today_rows(conn, row["id"], day) for row in accounts}

        accounts_payload = []
        for acc in accounts:
            acc_rows = rows_by_account.get(acc["id"], {})
            done = sum(1 for row in acc_rows.values() if row["status"] == "success")
            total = sum(
                1 for friend in friend_rows if friend["account_id"] == acc["id"] and friend["enabled"] and friend["account_enabled"]
            )
            accounts_payload.append(
                {
                    "id": acc["id"],
                    "name": acc["name"],
                    "enabled": bool(acc["enabled"]),
                    "logged_in": bool(acc["logged_in"]),
                    "state_uploaded": bool(acc["state_file"]) and (db.ACCOUNTS_DIR / acc["state_file"]).is_file() if acc["state_file"] else False,
                    "last_check_error": acc["last_check_error"],
                    "friends_total": total,
                    "friends_done_today": done,
                }
            )

        friends_payload = []
        stats = {"done": 0, "failed": 0, "total": 0}
        for friend in friend_rows:
            row = rows_by_account.get(friend["account_id"], {}).get(friend["id"])
            status = _friend_status(friend, row)
            if friend["enabled"] and friend["account_enabled"]:
                stats["total"] += 1
                if status == "done":
                    stats["done"] += 1
                elif status == "failed":
                    stats["failed"] += 1
            if account_id is not None and friend["account_id"] != account_id:
                continue
            friends_payload.append(
                {
                    "id": friend["id"],
                    "account_id": friend["account_id"],
                    "account_name": friend["account_name"],
                    "name": friend["name"],
                    "note": friend["note"] or "",
                    "enabled": bool(friend["enabled"]),
                    "message_count": friend["message_count"],
                    "streak": streak_by_account.get(friend["account_id"], {}).get(friend["id"], 0),
                    "status": status,
                    "last_message": row["last_message"] if row else None,
                    "last_error": row["last_error"] if row else None,
                    "last_attempt_at": row["last_attempt_at"] if row else None,
                    "success_at": row["success_at"] if row else None,
                    "attempts": row["attempts"] if row else 0,
                }
            )

        login_states = {}
        for acc_id, state in LOGIN_STATE.items():
            login_states[str(acc_id)] = {
                "status": state.get("status"),
                "message": state.get("message"),
                "qr_at": state.get("qr_at"),
                "has_qr": bool(state.get("qr")),
            }

        return {
            "date": day,
            "timezone": tz,
            "accounts": accounts_payload,
            "friends": friends_payload,
            "stats": stats,
            "run": runner.snapshot(),
            "scheduler": schedule_info(),
            "login": login_states,
        }
    finally:
        conn.close()


def _friend_status(friend, row) -> str:
    if not friend["account_enabled"]:
        return "account_disabled"
    if not friend["enabled"]:
        return "disabled"
    if friend["message_count"] == 0:
        return "no_messages"
    if row is None:
        return "waiting"
    if row["status"] == "success":
        return "done"
    if row["status"] in ("failed", "uncertain"):
        return "failed"
    return "pending"


# --------------------------------------------------------------------------
# 账号
# --------------------------------------------------------------------------

@protected.get("/accounts")
def list_accounts() -> dict:
    conn = db.connect()
    try:
        rows = conn.execute("SELECT * FROM accounts ORDER BY id").fetchall()
        return {"accounts": [_account_payload(row) for row in rows]}
    finally:
        conn.close()


def _account_payload(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "enabled": bool(row["enabled"]),
        "logged_in": bool(row["logged_in"]),
        "state_uploaded": bool(row["state_file"]) and (db.ACCOUNTS_DIR / row["state_file"]).is_file() if row["state_file"] else False,
        "last_check_at": row["last_check_at"],
        "last_check_error": row["last_check_error"],
        "created_at": row["created_at"],
    }


@protected.post("/accounts")
def create_account(payload: AccountPayload) -> dict:
    name = payload.name.strip()
    conn = db.connect()
    try:
        exists = conn.execute("SELECT 1 FROM accounts WHERE name = ?", (name,)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="账号名称已存在")
        cursor = conn.execute(
            "INSERT INTO accounts(name, enabled, created_at) VALUES(?, 1, ?)",
            (name, db.now_iso()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM accounts WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return {"account": _account_payload(row)}
    finally:
        conn.close()


@protected.patch("/accounts/{account_id}")
def patch_account(account_id: int, payload: AccountPatch) -> dict:
    conn = db.connect()
    try:
        row = _require_account(conn, account_id)
        updates: list[str] = []
        params: list = []
        if payload.name is not None:
            name = payload.name.strip()
            duplicate = conn.execute(
                "SELECT 1 FROM accounts WHERE name = ? AND id <> ?", (name, account_id)
            ).fetchone()
            if duplicate:
                raise HTTPException(status_code=409, detail="账号名称已存在")
            updates.append("name = ?")
            params.append(name)
        if payload.enabled is not None:
            updates.append("enabled = ?")
            params.append(1 if payload.enabled else 0)
        if updates:
            conn.execute(f"UPDATE accounts SET {', '.join(updates)} WHERE id = ?", [*params, account_id])
            conn.commit()
        row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        return {"account": _account_payload(row)}
    finally:
        conn.close()


@protected.delete("/accounts/{account_id}")
def delete_account(account_id: int) -> dict:
    conn = db.connect()
    try:
        row = _require_account(conn, account_id)
        task = LOGIN_TASKS.pop(account_id, None)
        if task is not None:
            task.cancel()
        VIEW_QUEUES.pop(account_id, None)
        LOGIN_STATE.pop(account_id, None)
        conn.execute("DELETE FROM spark_days WHERE account_id = ?", (account_id,))
        conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        conn.commit()
        if row["state_file"]:
            path = db.ACCOUNTS_DIR / row["state_file"]
            if path.is_file():
                try:
                    path.unlink()
                except OSError:
                    pass
        return {"ok": True}
    finally:
        conn.close()


def _require_account(conn, account_id: int):
    row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="账号不存在")
    return row


# --------------------------------------------------------------------------
# 登录（页面直连：实时二维码 + 用户亲手操作 / 检测 / 上传登录态）
# --------------------------------------------------------------------------

@protected.post("/accounts/{account_id}/login/import-pending")
def login_import_pending(account_id: int) -> dict:
    pending_path = db.DATA_DIR / "pending-login.json"
    if not pending_path.is_file():
        raise HTTPException(status_code=404, detail="没有可导入的登录态，请先在应用里完成全屏登录")
    try:
        data = json.loads(pending_path.read_text(encoding="utf-8"))
    except Exception:
        pending_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="登录态文件损坏，请重新登录")
    if str(data.get("account_id", "")) != str(account_id):
        raise HTTPException(status_code=409, detail="这份登录态属于另一个账号，请在对应账号下操作")
    saved_at = data.get("saved_at")
    if not isinstance(saved_at, (int, float)) or time.time() - float(saved_at) > 1800:
        pending_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="登录态已过期，请重新登录")
    if not isinstance(data.get("cookies"), list):
        pending_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="登录态缺少 Cookie 列表，请重新登录")
    try:
        state = normalize_cookie_list(data["cookies"])
    except ValueError as exc:
        pending_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"登录态无效：{exc}")
    names = {cookie["name"] for cookie in state["cookies"]}
    if "sessionid" not in names or "sid_tt" not in names:
        pending_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="登录态缺少关键 Cookie，请确认已在页面里登录成功")
    task = LOGIN_TASKS.pop(account_id, None)
    if task is not None:
        task.cancel()
    VIEW_QUEUES.pop(account_id, None)
    conn = db.connect()
    try:
        account = _require_account(conn, account_id)
        state_file = account["state_file"] or f"account-{account_id}.json"
        db.ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
        (db.ACCOUNTS_DIR / state_file).write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        conn.execute(
            "UPDATE accounts SET state_file = ?, logged_in = 1, last_check_at = ?, last_check_error = NULL WHERE id = ?",
            (state_file, db.now_iso(), account_id),
        )
        conn.commit()
    finally:
        conn.close()
    pending_path.unlink(missing_ok=True)
    return {"ok": True, "cookie_count": len(state["cookies"])}


@protected.post("/accounts/{account_id}/login/view/start")
async def login_view_start(account_id: int) -> dict:
    return await _start_login_session(account_id)


@protected.post("/accounts/{account_id}/login/start")
async def login_start_legacy(account_id: int) -> dict:
    # 旧版页面缓存仍在调用本接口，行为与 view/start 完全一致
    result = await _start_login_session(account_id)
    return {"status": "started", **result}


@protected.post("/accounts/{account_id}/login/sms/send")
async def login_sms_send(account_id: int, payload: SmsSendPayload) -> dict:
    phone = payload.phone.strip()
    if not re.fullmatch(r"1[3-9]\d{9}", phone):
        raise HTTPException(status_code=400, detail="请输入 11 位中国大陆手机号")
    _enqueue_login_command(account_id, "sms-send", phone)
    return {"ok": True, "message": "正在切到验证码登录并请求发送验证码"}


@protected.post("/accounts/{account_id}/login/sms/verify")
async def login_sms_verify(account_id: int, payload: SmsVerifyPayload) -> dict:
    code = payload.code.strip()
    if not re.fullmatch(r"\d{4,8}", code):
        raise HTTPException(status_code=400, detail="请输入短信验证码")
    _enqueue_login_command(account_id, "sms-verify", code)
    return {"ok": True, "message": "验证码已提交，正在登录"}


@protected.post("/accounts/{account_id}/login/sms/start")
@protected.post("/accounts/{account_id}/login/sms/code")
@protected.post("/accounts/{account_id}/login/sms/resend")
async def login_sms_legacy(account_id: int) -> dict:
    raise HTTPException(status_code=410, detail="页面版本已更新，请完全关闭本页面后重新打开再登录")


def _enqueue_login_command(account_id: int, kind: str, value: str) -> None:
    queue = VIEW_QUEUES.get(account_id)
    state = LOGIN_STATE.get(account_id) or {}
    if queue is None or state.get("mode") != "view":
        raise HTTPException(status_code=409, detail="页面直连模式未开启，请重新打开登录")
    if state.get("status") != "interactive":
        raise HTTPException(status_code=409, detail="登录页面尚未就绪，请稍等片刻")
    queue.put_nowait((kind, value))


async def _start_login_session(account_id: int) -> dict:
    if runner.is_running():
        raise HTTPException(status_code=409, detail="正在执行续火任务，请稍后再登录")
    if account_id in LOGIN_TASKS:
        # 同一账号已有登录会话：直接附着，网页端轮询现有状态即可（换设备/重开面板都不打断）
        state = LOGIN_STATE.get(account_id) or {}
        if state.get("status") in ("launching", "interactive"):
            return {"ok": True, "attached": True}
        raise HTTPException(status_code=409, detail="登录流程已在进行中，如需换种方式请先取消")
    conn = db.connect()
    try:
        account = _require_account(conn, account_id)
        state_file = account["state_file"] or f"account-{account_id}.json"
        if account["state_file"] != state_file:
            conn.execute("UPDATE accounts SET state_file = ? WHERE id = ?", (state_file, account_id))
            conn.commit()
        settings = db.settings_dict(conn)
    finally:
        conn.close()

    headless = _headless(settings)
    queue: "asyncio.Queue[tuple[str, str]]" = asyncio.Queue()
    VIEW_QUEUES[account_id] = queue
    LOGIN_STATE[account_id] = {
        "status": "launching",
        "message": "正在打开登录页面…",
        "qr": None,
        "qr_at": None,
        "mode": "view",
        "started_at": db.now_iso(),
    }

    def update(status: str, message: str) -> None:
        state = LOGIN_STATE.setdefault(account_id, {})
        state["status"] = status
        state["message"] = message

    def on_qr(data: bytes) -> None:
        state = LOGIN_STATE.setdefault(account_id, {})
        if not data:
            state["qr"] = None
            state["qr_at"] = None
            return
        encoded = base64.b64encode(data).decode("ascii")
        # 二维码内容变化才更新时间戳，避免网页端反复重载图片闪烁。
        if encoded != state.get("qr"):
            state["qr"] = encoded
            state["qr_at"] = time.time()

    def on_screen(data: bytes) -> None:
        state = LOGIN_STATE.setdefault(account_id, {})
        state["screen"] = data
        state["screen_at"] = time.time()

    async def worker() -> None:
        try:
            await interactive_login_view(
                db.ACCOUNTS_DIR / state_file,
                update,
                queue,
                on_qr=on_qr,
                on_screen=on_screen,
                headless=headless,
            )
            inner = db.connect()
            try:
                inner.execute(
                    "UPDATE accounts SET logged_in = 1, last_check_at = ?, last_check_error = NULL WHERE id = ?",
                    (db.now_iso(), account_id),
                )
                inner.commit()
            finally:
                inner.close()
        except asyncio.CancelledError:
            update("cancelled", "登录已取消")
            raise
        except Exception as exc:
            LOGGER.exception("页面直连登录失败")
            update("error", f"登录失败：{exc}")
        finally:
            VIEW_QUEUES.pop(account_id, None)
            LOGIN_TASKS.pop(account_id, None)

    task = asyncio.create_task(worker())
    LOGIN_TASKS[account_id] = task
    return {"ok": True, "headless": headless}


@protected.post("/accounts/{account_id}/login/view/input")
async def login_view_input(account_id: int, payload: ViewInputPayload) -> dict:
    queue = VIEW_QUEUES.get(account_id)
    state = LOGIN_STATE.get(account_id) or {}
    if queue is None or state.get("mode") != "view":
        raise HTTPException(status_code=409, detail="页面直连模式未开启，请重新打开登录")
    if state.get("status") != "interactive":
        raise HTTPException(status_code=409, detail="登录页面尚未就绪，请稍等片刻")
    if payload.kind == "tap":
        if payload.x is None or payload.y is None:
            raise HTTPException(status_code=400, detail="缺少点击坐标")
        value = f"{payload.x:.0f},{payload.y:.0f}"
    elif payload.kind == "drag":
        pts = payload.points or []
        if len(pts) < 2 or any(len(p) != 2 for p in pts):
            raise HTTPException(status_code=400, detail="拖动轨迹格式不正确")
        value = ";".join(f"{p[0]:.0f},{p[1]:.0f}" for p in pts[:120])
    elif payload.kind == "text":
        value = payload.text or ""
        if not value:
            raise HTTPException(status_code=400, detail="输入内容为空")
    elif payload.kind == "phone":
        value = (payload.text or "").strip()
        if not re.fullmatch(r"1[3-9]\d{9}", value):
            raise HTTPException(status_code=400, detail="请输入 11 位中国大陆手机号")
    else:
        value = ""
    await queue.put((payload.kind, value))
    return {"ok": True}


@protected.get("/accounts/{account_id}/login/state")
def login_state(account_id: int) -> dict:
    state = LOGIN_STATE.get(account_id) or {}
    return {
        "status": state.get("status") or "idle",
        "message": state.get("message") or "",
        "mode": state.get("mode"),
        "has_qr": bool(state.get("qr")),
        "qr_at": state.get("qr_at"),
        "has_screen": bool(state.get("screen")),
        "screen_at": state.get("screen_at"),
    }


@protected.get("/accounts/{account_id}/login/screen.png")
def login_screen(account_id: int) -> Response:
    state = LOGIN_STATE.get(account_id) or {}
    data = state.get("screen")
    if not data:
        raise HTTPException(status_code=404, detail="页面画面尚未生成")
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@protected.get("/accounts/{account_id}/login/qr.png")
def login_qr(account_id: int) -> Response:
    state = LOGIN_STATE.get(account_id) or {}
    data = state.get("qr")
    if not data:
        raise HTTPException(status_code=404, detail="二维码尚未生成")
    return Response(
        content=base64.b64decode(data),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@protected.post("/accounts/{account_id}/login/cancel")
def login_cancel(account_id: int) -> dict:
    task = LOGIN_TASKS.get(account_id)
    if task is not None:
        task.cancel()
    VIEW_QUEUES.pop(account_id, None)
    return {"ok": True}


@protected.post("/accounts/{account_id}/check")
async def check_login(account_id: int) -> dict:
    if runner.is_running():
        raise HTTPException(status_code=409, detail="正在执行续火任务，请稍后再检测")
    if account_id in LOGIN_TASKS:
        raise HTTPException(status_code=409, detail="登录流程已在进行中")
    conn = db.connect()
    try:
        account = _require_account(conn, account_id)
        if not account["state_file"]:
            raise HTTPException(status_code=400, detail="尚未登录或上传登录态")
        state_file = account["state_file"]
        settings = db.settings_dict(conn)
    finally:
        conn.close()
    state_path = db.ACCOUNTS_DIR / state_file
    if not state_path.is_file():
        raise HTTPException(status_code=400, detail="登录态文件不存在，请重新扫码登录")

    LOGIN_STATE[account_id] = {
        "status": "checking",
        "message": "正在打开抖音私信页检测登录…",
        "qr": None,
        "qr_at": None,
        "started_at": db.now_iso(),
    }

    async def worker() -> None:
        try:
            async with open_session(state_path, headless=_headless(settings)) as session:
                await open_private_messages(session.page)
                try:
                    await save_storage_state(session.context, state_path)
                except Exception:
                    pass
            inner = db.connect()
            try:
                inner.execute(
                    "UPDATE accounts SET logged_in = 1, last_check_at = ?, last_check_error = NULL WHERE id = ?",
                    (db.now_iso(), account_id),
                )
                inner.commit()
            finally:
                inner.close()
            LOGIN_STATE[account_id].update(status="ok", message="登录正常")
        except (AuthenticationError, RiskControlError) as exc:
            inner = db.connect()
            try:
                inner.execute(
                    "UPDATE accounts SET logged_in = 0, last_check_at = ?, last_check_error = ? WHERE id = ?",
                    (db.now_iso(), str(exc), account_id),
                )
                inner.commit()
            finally:
                inner.close()
            LOGIN_STATE[account_id].update(status="error", message=str(exc))
        except Exception as exc:
            LOGGER.exception("登录检测失败")
            LOGIN_STATE[account_id].update(status="error", message=f"检测失败：{exc}")
        finally:
            LOGIN_TASKS.pop(account_id, None)

    task = asyncio.create_task(worker())
    LOGIN_TASKS[account_id] = task
    return {"ok": True}


@protected.post("/accounts/{account_id}/state")
async def upload_state(account_id: int, file: UploadFile = File(...)) -> dict:
    if account_id in LOGIN_TASKS:
        raise HTTPException(status_code=409, detail="登录流程进行中")
    raw = await file.read()
    if len(raw) > 3 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件过大（上限 3MB）")
    try:
        data = __import__("json").loads(raw.decode("utf-8-sig"))
    except Exception:
        raise HTTPException(status_code=400, detail="不是合法的 JSON 文件")
    if isinstance(data, list):
        try:
            data = normalize_cookie_list(data)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    if not isinstance(data, dict) or not isinstance(data.get("cookies"), list):
        raise HTTPException(status_code=400, detail="登录态格式不正确，需要 storage-state.json 或 Cookie 数组")
    data.setdefault("origins", [])

    conn = db.connect()
    try:
        account = _require_account(conn, account_id)
        state_file = account["state_file"] or f"account-{account_id}.json"
        (db.ACCOUNTS_DIR / state_file).write_text(
            __import__("json").dumps(data, ensure_ascii=False), encoding="utf-8"
        )
        conn.execute(
            "UPDATE accounts SET state_file = ?, logged_in = 0, last_check_error = NULL WHERE id = ?",
            (state_file, account_id),
        )
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


def _headless(settings: dict[str, str]) -> bool:
    if os.environ.get("SPARKFIRE_HEADLESS") == "1":
        return True
    return settings.get("show_browser") != "1"


# --------------------------------------------------------------------------
# 好友与消息
# --------------------------------------------------------------------------

@protected.get("/friends")
def list_friends(account_id: int | None = None) -> dict:
    conn = db.connect()
    try:
        query = "SELECT f.*, a.name AS account_name FROM friends f JOIN accounts a ON a.id = f.account_id"
        params: list = []
        if account_id is not None:
            query += " WHERE f.account_id = ?"
            params.append(account_id)
        query += " ORDER BY f.account_id, f.id"
        rows = conn.execute(query, params).fetchall()
        friends = []
        for row in rows:
            messages = conn.execute(
                "SELECT * FROM messages WHERE friend_id = ? ORDER BY sort_order, id",
                (row["id"],),
            ).fetchall()
            friends.append(
                {
                    "id": row["id"],
                    "account_id": row["account_id"],
                    "account_name": row["account_name"],
                    "name": row["name"],
                    "note": row["note"] or "",
                    "enabled": bool(row["enabled"]),
                    "messages": [
                        {"id": m["id"], "kind": m["kind"], "content": m["content"] or ""} for m in messages
                    ],
                }
            )
        return {"friends": friends}
    finally:
        conn.close()


@protected.post("/friends")
def create_friend(payload: FriendPayload) -> dict:
    conn = db.connect()
    try:
        _require_account(conn, payload.account_id)
        name = payload.name.strip()
        try:
            cursor = conn.execute(
                "INSERT INTO friends(account_id, name, note, enabled, created_at) VALUES(?, ?, ?, ?, ?)",
                (payload.account_id, name, payload.note.strip(), 1 if payload.enabled else 0, db.now_iso()),
            )
            conn.commit()
        except Exception:
            raise HTTPException(status_code=409, detail="该账号下已有同名好友")
        return {"id": cursor.lastrowid}
    finally:
        conn.close()


@protected.patch("/friends/{friend_id}")
def patch_friend(friend_id: int, payload: FriendPatch) -> dict:
    conn = db.connect()
    try:
        row = _require_friend(conn, friend_id)
        updates: list[str] = []
        params: list = []
        if payload.name is not None:
            name = payload.name.strip()
            duplicate = conn.execute(
                "SELECT 1 FROM friends WHERE account_id = ? AND name = ? AND id <> ?",
                (row["account_id"], name, friend_id),
            ).fetchone()
            if duplicate:
                raise HTTPException(status_code=409, detail="该账号下已有同名好友")
            updates.append("name = ?")
            params.append(name)
        if payload.note is not None:
            updates.append("note = ?")
            params.append(payload.note.strip())
        if payload.enabled is not None:
            updates.append("enabled = ?")
            params.append(1 if payload.enabled else 0)
        if updates:
            conn.execute(f"UPDATE friends SET {', '.join(updates)} WHERE id = ?", [*params, friend_id])
            conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@protected.delete("/friends/{friend_id}")
def delete_friend(friend_id: int) -> dict:
    conn = db.connect()
    try:
        _require_friend(conn, friend_id)
        conn.execute("DELETE FROM friends WHERE id = ?", (friend_id,))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


def _require_friend(conn, friend_id: int):
    row = conn.execute("SELECT * FROM friends WHERE id = ?", (friend_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="好友不存在")
    return row


@protected.post("/friends/{friend_id}/messages")
def add_message(friend_id: int, payload: MessagePayload) -> dict:
    conn = db.connect()
    try:
        _require_friend(conn, friend_id)
        content = _validate_message_content(payload.kind, payload.content)
        cursor = conn.execute(
            "INSERT INTO messages(friend_id, kind, content, sort_order) "
            "VALUES(?, ?, ?, (SELECT COALESCE(MAX(sort_order), 0) + 1 FROM messages WHERE friend_id = ?))",
            (friend_id, payload.kind, content, friend_id),
        )
        conn.commit()
        return {"id": cursor.lastrowid}
    finally:
        conn.close()


@protected.patch("/messages/{message_id}")
def patch_message(message_id: int, payload: MessagePayload) -> dict:
    conn = db.connect()
    try:
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="消息不存在")
        content = _validate_message_content(payload.kind, payload.content)
        conn.execute(
            "UPDATE messages SET kind = ?, content = ? WHERE id = ?",
            (payload.kind, content, message_id),
        )
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@protected.delete("/messages/{message_id}")
def delete_message(message_id: int) -> dict:
    conn = db.connect()
    try:
        conn.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


def _validate_message_content(kind: str, content: str) -> str:
    content = content.strip()
    if kind == "text":
        if not content:
            raise HTTPException(status_code=400, detail="文字不能为空")
        if len(content) > 500:
            raise HTTPException(status_code=400, detail="文字过长（上限 500 字）")
        return content
    if kind == "sticker":
        if content not in sticker_names():
            raise HTTPException(status_code=400, detail="不支持的表情")
        return content
    if kind == "image":
        path = (db.DATA_DIR / content).resolve()
        uploads_root = db.UPLOADS_DIR.resolve()
        if not str(path).startswith(str(uploads_root) + os.sep) or not path.is_file():
            raise HTTPException(status_code=400, detail="图片不存在，请先上传")
        return content
    raise HTTPException(status_code=400, detail="不支持的消息类型")


@protected.get("/stickers")
def stickers() -> dict:
    from server.runner import load_stickers

    return {
        "stickers": [
            {"name": sticker.name, "category": sticker.category or ""}
            for sticker in load_stickers().values()
        ]
    }


@protected.post("/upload")
async def upload_image(file: UploadFile = File(...)) -> dict:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_IMAGE_SUFFIXES:
        raise HTTPException(status_code=400, detail="仅支持 PNG/JPG/GIF/WEBP 图片")
    contents = await file.read()
    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="图片过大（上限 10MB）")
    name = f"{uuid.uuid4().hex}{suffix}"
    (db.UPLOADS_DIR / name).write_bytes(contents)
    return {"path": f"uploads/{name}"}


@protected.get("/files/{name}")
def serve_upload(name: str) -> FileResponse:
    if not re.fullmatch(r"[a-f0-9]{32}\.(png|jpg|jpeg|gif|webp)", name):
        raise HTTPException(status_code=404, detail="文件不存在")
    path = db.UPLOADS_DIR / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(path)


# --------------------------------------------------------------------------
# 运行 / 记录
# --------------------------------------------------------------------------

@protected.post("/run")
async def run_now(payload: RunPayload) -> dict:
    if runner.is_running():
        raise HTTPException(status_code=409, detail="已有任务正在运行")
    if LOGIN_TASKS:
        raise HTTPException(status_code=409, detail="登录或检测进行中，请稍后再试")
    if payload.force and payload.friend_id is None:
        raise HTTPException(status_code=400, detail="强制补发只能针对单个好友")
    try:
        asyncio.get_running_loop().create_task(
            runner.run(
                account_id=payload.account_id,
                friend_id=payload.friend_id,
                force=payload.force,
                trigger="manual",
            )
        )
    except RunBusy:
        raise HTTPException(status_code=409, detail="已有任务正在运行")
    return {"started": True}


@protected.get("/run/state")
def run_state() -> dict:
    return runner.snapshot()


@protected.get("/history")
def history(days: int = 30, account_id: int | None = None) -> dict:
    conn = db.connect()
    try:
        days = max(1, min(days, 120))
        records = store.history(conn, days=days, account_id=account_id)
        runs = [
            dict(row)
            for row in conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 20").fetchall()
        ]
        return {"records": records, "runs": runs}
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 设置
# --------------------------------------------------------------------------

@protected.get("/settings")
def get_settings() -> dict:
    conn = db.connect()
    try:
        settings = db.settings_dict(conn)
        return {
            "settings": {
                "auto_enabled": settings.get("auto_enabled") == "1",
                "schedule_time": settings.get("schedule_time", "09:00"),
                "cutoff_time": settings.get("cutoff_time", "23:30"),
                "min_interval": float(settings.get("min_interval", "45")),
                "max_interval": float(settings.get("max_interval", "51")),
                "max_attempts": int(settings.get("max_attempts", "3")),
                "retry_backoff_minutes": int(settings.get("retry_backoff_minutes", "30")),
                "show_browser": settings.get("show_browser") == "1",
                "bionic_enabled": settings.get("bionic_enabled", "1") == "1",
                "radar_enabled": settings.get("radar_enabled", "1") == "1",
                "timezone": settings.get("timezone", "Asia/Shanghai"),
            },
            "ddns": {
                "enabled": settings.get("ddns_enabled") == "1",
                "zone": settings.get("ddns_zone", ""),
                "domain": settings.get("ddns_domain", ""),
                "has_token": bool(settings.get("ddns_token")),
            },
            "stickers": [{"name": name, "category": ""} for name in sticker_names()],
            "phone": _phone_access(),
        }
    finally:
        conn.close()


@protected.patch("/settings")
def patch_settings(payload: SettingsPayload) -> dict:
    conn = db.connect()
    try:
        updates: dict[str, str] = {}
        if payload.auto_enabled is not None:
            updates["auto_enabled"] = "1" if payload.auto_enabled else "0"
        for field_name in ("schedule_time", "cutoff_time"):
            value = getattr(payload, field_name)
            if value is not None:
                if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value.strip()):
                    raise HTTPException(status_code=400, detail="时间格式应为 HH:MM")
                updates[field_name] = value.strip()
        if payload.min_interval is not None or payload.max_interval is not None:
            current = db.settings_dict(conn)
            try:
                low = payload.min_interval if payload.min_interval is not None else float(current.get("min_interval", "45"))
                high = payload.max_interval if payload.max_interval is not None else float(current.get("max_interval", "51"))
            except ValueError:
                raise HTTPException(status_code=400, detail="间隔必须是数字")
            if low < 0 or high < low or high > 300:
                raise HTTPException(status_code=400, detail="间隔需满足 0 ≤ 最小 ≤ 最大 ≤ 300 秒")
            updates["min_interval"] = f"{low:g}"
            updates["max_interval"] = f"{high:g}"
        if payload.max_attempts is not None:
            if not 1 <= payload.max_attempts <= 10:
                raise HTTPException(status_code=400, detail="最大尝试次数需在 1-10 之间")
            updates["max_attempts"] = str(payload.max_attempts)
        if payload.retry_backoff_minutes is not None:
            if not 5 <= payload.retry_backoff_minutes <= 240:
                raise HTTPException(status_code=400, detail="重试间隔需在 5-240 分钟之间")
            updates["retry_backoff_minutes"] = str(payload.retry_backoff_minutes)
        if payload.show_browser is not None:
            updates["show_browser"] = "1" if payload.show_browser else "0"
        if payload.bionic_enabled is not None:
            updates["bionic_enabled"] = "1" if payload.bionic_enabled else "0"
        if payload.radar_enabled is not None:
            updates["radar_enabled"] = "1" if payload.radar_enabled else "0"
        if payload.ddns_enabled is not None:
            updates["ddns_enabled"] = "1" if payload.ddns_enabled else "0"
        hostname_re = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")
        for field_name in ("ddns_zone", "ddns_domain"):
            value = getattr(payload, field_name)
            if value is not None:
                value = value.strip().lower()
                if value and not hostname_re.match(value):
                    raise HTTPException(status_code=400, detail="域名格式不正确")
                updates[field_name] = value
        if payload.ddns_token is not None and payload.ddns_token.strip():
            updates["ddns_token"] = payload.ddns_token.strip()
        for key, value in updates.items():
            db.set_setting(conn, key, value)
        return {"ok": True}
    finally:
        conn.close()


@protected.get("/ddns/status")
def ddns_status() -> dict:
    conn = db.connect()
    try:
        cfg = db.settings_dict(conn)
    finally:
        conn.close()
    return {
        "enabled": cfg.get("ddns_enabled") == "1",
        "zone": cfg.get("ddns_zone", ""),
        "domain": cfg.get("ddns_domain", ""),
        "has_token": bool(cfg.get("ddns_token")),
        "local_ipv6": ddns.current_ipv6s(),
        "runtime": dict(ddns.STATE),
    }


@protected.post("/ddns/sync")
async def ddns_sync() -> dict:
    return await asyncio.to_thread(ddns.sync_once)


@protected.post("/password")
def change_password(payload: PasswordPayload, request: Request) -> dict:
    conn = db.connect()
    try:
        stored = db.get_setting(conn, "password_hash")
        admin = db.get_setting(conn, "admin_password_hash")
        # 手机本地版：本机免密进入后可首次设定密码（供局域网 / 公网访问使用），无需原密码。
        first_time_local = auth.LOCAL_TRUST and auth.is_local_request(request) and not stored
        if not first_time_local:
            old_ok = (bool(stored) and auth.verify_password(payload.old_password, stored)) or (
                bool(admin) and auth.verify_password(payload.old_password, admin)
            )
            if not old_ok:
                raise HTTPException(status_code=400, detail="原密码不正确")
        db.set_setting(conn, "password_hash", auth.hash_password(payload.new_password))
        return {"ok": True}
    finally:
        conn.close()


@protected.get("/history/runs")
def history_runs() -> dict:
    conn = db.connect()
    try:
        runs = [dict(row) for row in conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 50").fetchall()]
        return {"runs": runs}
    finally:
        conn.close()


def _phone_access() -> dict:
    port = int(os.environ.get("SPARKFIRE_PORT", "8899"))
    urls: list[str] = []
    for ip in _local_ipv4():
        urls.append(f"http://{ip}:{port}")
    return {"urls": urls, "port": port}


def _local_ipv4() -> list[str]:
    addresses: set[str] = set()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("223.5.5.5", 80))
            addresses.add(sock.getsockname()[0])
        finally:
            sock.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                addresses.add(ip)
    except OSError:
        pass
    return sorted(addresses)


@protected.get("/qr.png")
def qr_png(text: str) -> Response:
    if not text or len(text) > 400:
        raise HTTPException(status_code=400, detail="内容不合法")
    image = qrcode.make(text)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return Response(
        content=buffer.getvalue(),
        media_type="image/png",
        headers={"Cache-Control": "no-cache"},
    )


# --------------------------------------------------------------------------
# 静态前端
# --------------------------------------------------------------------------

app.include_router(protected)
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")


@app.get("/manifest.webmanifest")
def manifest() -> FileResponse:
    return FileResponse(WEB_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker() -> FileResponse:
    return FileResponse(
        WEB_DIR / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"}
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/favicon.ico")
def favicon() -> FileResponse:
    return FileResponse(WEB_DIR / "static" / "icons" / "favicon-32.png")


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
