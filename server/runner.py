"""续火执行器：按「账号 + 好友 + 日期」唯一键发送，带失败重试与状态上报。"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import time
from copy import deepcopy
from pathlib import Path

import engine.bionic as bionic
import engine.radar as radar
import server.db as db
import server.store as store
from engine.browser import (
    AuthenticationError,
    RiskControlError,
    open_private_messages,
    open_session,
    save_storage_state,
    verify_login,
)
from engine.douyin import DouyinChat, PageOperationError
from engine.models import Message, Sticker
from engine.sender import send_message

LOGGER = logging.getLogger("sparkfire")

STICKERS_FILE = Path(__file__).resolve().parent.parent / "engine" / "stickers.json"

UNCERTAIN_KEYWORDS = ("无法确认", "未能确认", "没有检测到", "不确定")


class RunBusy(RuntimeError):
    pass


def load_stickers() -> dict[str, Sticker]:
    try:
        raw = json.loads(STICKERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    result: dict[str, Sticker] = {}
    for name, item in raw.items():
        if not isinstance(item, dict):
            continue
        result[name] = Sticker(
            name=name,
            category=item.get("category"),
            accessible_name=item.get("accessible_name"),
            fallback_index=item.get("fallback_index"),
        )
    return result


def sticker_names() -> list[str]:
    return list(load_stickers().keys())


def _message_summary(message: Message) -> str:
    if message.type == "text":
        content = (message.content or "").strip()
        return content if len(content) <= 40 else content[:40] + "…"
    if message.type == "douyin_sticker":
        return f"[表情] {message.sticker}"
    if message.type == "image":
        return "[图片]"
    return "[消息]"


def _build_message(row) -> Message:
    kind = row["kind"]
    content = row["content"] or ""
    if kind == "text":
        if not content.strip():
            raise ValueError("文字内容为空")
        return Message(type="text", content=content)
    if kind == "sticker":
        stickers = load_stickers()
        if content not in stickers:
            raise ValueError(f"未知表情: {content}")
        return Message(type="douyin_sticker", sticker=content)
    if kind == "image":
        path = (db.DATA_DIR / content).resolve()
        uploads_root = db.UPLOADS_DIR.resolve()
        if not str(path).startswith(str(uploads_root) + os.sep) or not path.is_file():
            raise ValueError("图片文件不存在，请重新上传")
        return Message(type="image", path=path)
    raise ValueError(f"不支持的消息类型: {kind}")


def _interval(settings: dict[str, str]) -> float:
    try:
        low = float(settings.get("min_interval", "45"))
        high = float(settings.get("max_interval", "51"))
    except ValueError:
        low, high = 4.0, 9.0
    if high < low:
        low, high = high, low
    return random.uniform(max(0.0, low), max(0.0, high))


def _force_headless(settings: dict[str, str]) -> bool:
    if os.environ.get("SPARKFIRE_HEADLESS") == "1":
        return True
    return settings.get("show_browser") != "1"


class SparkRunner:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self.state: dict = self._initial_state()

    @staticmethod
    def _initial_state() -> dict:
        return {
            "running": False,
            "trigger": "",
            "started_at": None,
            "finished_at": None,
            "current": None,
            "ok": 0,
            "failed": 0,
            "skipped": 0,
            "error": None,
            "accounts": {},
            "logs": [],
        }

    def is_running(self) -> bool:
        return self.state["running"]

    def snapshot(self) -> dict:
        snap = deepcopy(self.state)
        snap["radar"] = radar.snapshot()
        return snap

    def _log(self, level: str, text: str) -> None:
        entry = {"t": time.strftime("%H:%M:%S"), "level": level, "text": text}
        self.state["logs"].append(entry)
        del self.state["logs"][:-300]
        LOGGER.info("[%s] %s", level, text)

    async def run(
        self,
        account_id: int | None = None,
        friend_id: int | None = None,
        force: bool = False,
        trigger: str = "manual",
    ) -> None:
        if self._lock.locked():
            raise RunBusy("已有任务正在运行")
        async with self._lock:
            self.state = self._initial_state()
            self.state.update(running=True, trigger=trigger, started_at=db.now_iso())
            conn = db.connect()
            run_id = store.start_run(conn, trigger)
            status = "done"
            error_summary: str | None = None
            try:
                settings = db.settings_dict(conn)
                tz = settings.get("timezone", "Asia/Shanghai")
                max_attempts = int(settings.get("max_attempts", "3") or 3)
                backoff = int(settings.get("retry_backoff_minutes", "30") or 30)
                headless = _force_headless(settings)
                bionic.set_enabled(settings.get("bionic_enabled", "1") == "1")
                radar.set_enabled(settings.get("radar_enabled", "1") == "1")

                accounts = conn.execute(
                    "SELECT * FROM accounts WHERE enabled = 1 ORDER BY id"
                ).fetchall()
                if friend_id is not None:
                    friend = conn.execute("SELECT * FROM friends WHERE id = ?", (friend_id,)).fetchone()
                    if friend is None:
                        raise ValueError("好友不存在")
                    accounts = [row for row in accounts if row["id"] == friend["account_id"]]
                    if not accounts:
                        raise ValueError("好友所属账号已停用")
                if account_id is not None:
                    accounts = [row for row in accounts if row["id"] == account_id]

                if not accounts:
                    self._log("warn", "没有可执行的账号，请先在设置中添加账号并扫码登录")
                    status = "error"
                    error_summary = "没有可执行的账号"
                    return

                self._log("info", f"开始续火（{'自动' if trigger == 'auto' else '手动'}），共 {len(accounts)} 个账号")
                for account in accounts:
                    if not self.state["running"]:
                        break
                    try:
                        await self._run_account(
                            conn, account, settings, tz, max_attempts, backoff, headless, friend_id, force
                        )
                    except Exception as exc:
                        LOGGER.exception("账号执行异常")
                        acc_state = self.state["accounts"].setdefault(
                            account["id"],
                            {"name": account["name"], "status": "failed", "ok": 0, "failed": 0,
                             "skipped": 0, "error": None, "friends": []},
                        )
                        acc_state["status"] = "failed"
                        acc_state["error"] = str(exc)
                        self.state["error"] = str(exc)
                        status = "partial"
            except Exception as exc:
                LOGGER.exception("续火任务异常")
                self.state["error"] = str(exc)
                self._log("error", f"任务异常: {exc}")
                status = "error" if self.state["ok"] == 0 else "partial"
                error_summary = str(exc)
            finally:
                self.state["finished_at"] = db.now_iso()
                self.state["running"] = False
                self.state["current"] = None
                try:
                    store.finish_run(
                        conn,
                        run_id,
                        status="partial" if status == "done" and self.state["failed"] else status,
                        ok=self.state["ok"],
                        failed=self.state["failed"],
                        skipped=self.state["skipped"],
                        error=error_summary,
                    )
                    store.prune(conn)
                except Exception:
                    LOGGER.exception("收尾失败")
                conn.close()
                self._log(
                    "info",
                    f"本次结束：成功 {self.state['ok']}，失败 {self.state['failed']}，跳过 {self.state['skipped']}",
                )

    async def _run_account(
        self,
        conn,
        account,
        settings: dict[str, str],
        tz: str,
        max_attempts: int,
        backoff_minutes: int,
        headless: bool,
        only_friend_id: int | None,
        force: bool,
    ) -> None:
        account_id = account["id"]
        acc_state = {
            "name": account["name"],
            "status": "running",
            "ok": 0,
            "failed": 0,
            "skipped": 0,
            "error": None,
            "friends": [],
        }
        self.state["accounts"][account_id] = acc_state
        self.state["current"] = account["name"]

        query = "SELECT * FROM friends WHERE account_id = ? AND enabled = 1"
        params: list = [account_id]
        if only_friend_id is not None:
            query += " AND id = ?"
            params.append(only_friend_id)
        query += " ORDER BY id"
        friends = conn.execute(query, params).fetchall()
        if not friends:
            acc_state["status"] = "done"
            self._log("info", f"[{account['name']}] 没有启用的好友")
            return

        state_file = account["state_file"]
        state_path = db.ACCOUNTS_DIR / state_file if state_file else None
        if not state_path or not state_path.is_file():
            acc_state["status"] = "failed"
            acc_state["error"] = "尚未登录，请先在设置中扫码登录"
            self._log("warn", f"[{account['name']}] 尚未登录，跳过")
            return

        stickers = load_stickers()
        auth_error: Exception | None = None
        try:
            async with open_session(state_path, headless=headless) as session:
                page = session.page
                self._log("info", f"[{account['name']}] 打开抖音私信页")
                await open_private_messages(page)
                await radar.check(page, "打开私信页")
                chat = DouyinChat(page, timeout_ms=15_000)

                for friend in friends:
                    if auth_error is not None:
                        break
                    day = db.today_str(tz)
                    claim = store.claim(
                        conn,
                        account_id,
                        friend["id"],
                        friend["name"],
                        day,
                        max_attempts=max_attempts,
                        backoff_minutes=backoff_minutes,
                        force=force,
                    )
                    if not claim.allowed:
                        self.state["skipped"] += 1
                        acc_state["skipped"] += 1
                        acc_state["friends"].append(
                            {"id": friend["id"], "name": friend["name"], "result": "skipped", "detail": claim.reason}
                        )
                        continue

                    message_rows = conn.execute(
                        "SELECT * FROM messages WHERE friend_id = ? AND content IS NOT NULL "
                        "ORDER BY sort_order, id",
                        (friend["id"],),
                    ).fetchall()
                    message_rows = [row for row in message_rows if (row["content"] or "").strip()]
                    if not message_rows:
                        store.mark_failure(conn, account_id, friend["id"], day, "没有配置消息内容")
                        self.state["failed"] += 1
                        acc_state["failed"] += 1
                        acc_state["friends"].append(
                            {"id": friend["id"], "name": friend["name"], "result": "failed", "detail": "没有配置消息"}
                        )
                        self._log("warn", f"[{account['name']}] {friend['name']}：没有配置消息，已跳过")
                        continue

                    row = random.choice(message_rows)
                    try:
                        message = _build_message(row)
                    except ValueError as exc:
                        store.mark_failure(conn, account_id, friend["id"], day, str(exc))
                        self.state["failed"] += 1
                        acc_state["failed"] += 1
                        self._log("error", f"[{account['name']}] {friend['name']}：{exc}")
                        continue

                    summary = _message_summary(message)
                    try:
                        await verify_login(page, timeout_ms=3_000)
                        await radar.check(page, f"发送前（{friend['name']}）")
                        await chat.open_target(friend["name"], retries=1)
                        await send_message(page, chat, message, stickers)
                        store.mark_success(conn, account_id, friend["id"], day, summary)
                        self.state["ok"] += 1
                        acc_state["ok"] += 1
                        acc_state["friends"].append(
                            {"id": friend["id"], "name": friend["name"], "result": "ok", "detail": summary}
                        )
                        self._log("ok", f"[{account['name']}] {friend['name']}：已续火花（{summary}）")
                    except (AuthenticationError, RiskControlError) as exc:
                        store.mark_failure(conn, account_id, friend["id"], day, str(exc))
                        self.state["failed"] += 1
                        acc_state["failed"] += 1
                        auth_error = exc
                        acc_state["friends"].append(
                            {"id": friend["id"], "name": friend["name"], "result": "failed", "detail": str(exc)}
                        )
                        self._log("error", f"[{account['name']}] {exc}，本账号暂停")
                        break
                    except PageOperationError as exc:
                        text = str(exc)
                        uncertain = any(keyword in text for keyword in UNCERTAIN_KEYWORDS)
                        store.mark_failure(conn, account_id, friend["id"], day, text, uncertain=uncertain)
                        self.state["failed"] += 1
                        acc_state["failed"] += 1
                        acc_state["friends"].append(
                            {"id": friend["id"], "name": friend["name"], "result": "failed", "detail": text}
                        )
                        self._log("error", f"[{account['name']}] {friend['name']}：{text}")
                    except Exception as exc:
                        store.mark_failure(conn, account_id, friend["id"], day, str(exc))
                        self.state["failed"] += 1
                        acc_state["failed"] += 1
                        acc_state["friends"].append(
                            {"id": friend["id"], "name": friend["name"], "result": "failed", "detail": str(exc)}
                        )
                        self._log("error", f"[{account['name']}] {friend['name']}：{exc}")

                    # 发送后雷达扫描：风控弹窗一旦出现立即中止本账号，
                    # 不再逐个好友撞墙式重试（命中异常由外层账号级处理）。
                    await radar.check(page, f"发送后（{friend['name']}）")

                    await asyncio.sleep(_interval(settings))

                if auth_error is None:
                    try:
                        await save_storage_state(session.context, state_path)
                    except Exception:
                        LOGGER.exception("保存登录状态失败")

                acc_state["status"] = "done" if auth_error is None else "failed"
                if auth_error is not None:
                    acc_state["error"] = str(auth_error)
                    # 运行中掉线：同步账号真实状态，避免调度器继续拿失效会话空跑
                    conn.execute(
                        "UPDATE accounts SET logged_in = 0, last_check_at = ?, last_check_error = ? WHERE id = ?",
                        (db.now_iso(), str(auth_error), account_id),
                    )
                    conn.commit()
        except (AuthenticationError, RiskControlError) as exc:
            acc_state["status"] = "failed"
            acc_state["error"] = str(exc)
            self.state["error"] = str(exc)
            suffix = "" if isinstance(exc, RiskControlError) else "，请重新扫码登录"
            self._log("error", f"[{account['name']}] {exc}{suffix}")
            conn.execute(
                "UPDATE accounts SET logged_in = 0, last_check_at = ?, last_check_error = ? WHERE id = ?",
                (db.now_iso(), str(exc), account_id),
            )
            conn.commit()
        except Exception as exc:
            acc_state["status"] = "failed"
            acc_state["error"] = str(exc)
            self.state["error"] = str(exc)
            LOGGER.exception("账号执行失败")
            self._log("error", f"[{account['name']}] 执行失败：{exc}")
