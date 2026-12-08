"""火花记录存储：唯一键 = 账号 + 好友 + 日期。

设计要点（相对原版 task_id:日期:好友:消息哈希 的改进）：
1. 锁的粒度是「好友 + 自然日」：改文案、换顺序、重复点击、手动补跑都不会重复发。
2. 记录带状态机：pending / success / failed / uncertain。
   - success 当天锁定；
   - failed / uncertain 按退避间隔自动重试，直到次数用尽；
   - 进程崩溃遗留的 pending 视为可重试（超过退避后）。
3. 记录持久化在 SQLite，断电、重启、当天开机晚了都能续上（配合调度器的补跑窗口）。
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from server.db import now_iso, today_str

STATUS_PENDING = "pending"
STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_UNCERTAIN = "uncertain"

# 崩溃遗留的 pending 超过该时长即视为可重试，避免一处卡死全天。
IN_FLIGHT_GRACE_SECONDS = 15 * 60


@dataclass
class Claim:
    allowed: bool
    reason: str = ""
    attempts: int = 0
    status: str = ""


def claim(
    conn: sqlite3.Connection,
    account_id: int,
    friend_id: int,
    friend_name: str,
    day: str,
    *,
    max_attempts: int = 3,
    backoff_minutes: int = 30,
    force: bool = False,
) -> Claim:
    """原子地占用今天这一次火花发送权。"""
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(
            "SELECT * FROM spark_days WHERE account_id = ? AND friend_id = ? AND day = ?",
            (account_id, friend_id, day),
        ).fetchone()
        now = time.time()

        if row is not None:
            status = row["status"]
            attempts = row["attempts"]
            last_ts = row["last_attempt_ts"] or 0
            if status == STATUS_SUCCESS and not force:
                conn.rollback()
                return Claim(False, "done", attempts, status)
            if not force:
                if status != STATUS_SUCCESS and attempts >= max_attempts:
                    conn.rollback()
                    return Claim(False, "exhausted", attempts, status)
                if status != STATUS_SUCCESS and now - last_ts < backoff_minutes * 60:
                    conn.rollback()
                    return Claim(False, "backoff", attempts, status)
            new_attempts = attempts + 1
            conn.execute(
                "UPDATE spark_days SET status = ?, attempts = ?, last_attempt_at = ?, "
                "last_attempt_ts = ?, friend_name = ?, last_error = NULL "
                "WHERE account_id = ? AND friend_id = ? AND day = ?",
                (
                    STATUS_PENDING if status != STATUS_SUCCESS else STATUS_SUCCESS,
                    new_attempts,
                    now_iso(),
                    now,
                    friend_name,
                    account_id,
                    friend_id,
                    day,
                ),
            )
            conn.commit()
            return Claim(True, "", new_attempts, STATUS_PENDING)

        conn.execute(
            "INSERT INTO spark_days(account_id, friend_id, friend_name, day, status, attempts, "
            "first_attempt_at, last_attempt_at, last_attempt_ts) "
            "VALUES(?, ?, ?, ?, ?, 1, ?, ?, ?)",
            (account_id, friend_id, friend_name, day, STATUS_PENDING, now_iso(), now_iso(), now),
        )
        conn.commit()
        return Claim(True, "", 1, STATUS_PENDING)
    except Exception:
        conn.rollback()
        raise


def mark_success(
    conn: sqlite3.Connection,
    account_id: int,
    friend_id: int,
    day: str,
    message_summary: str,
) -> None:
    conn.execute(
        "UPDATE spark_days SET status = ?, sent_count = sent_count + 1, last_message = ?, "
        "last_error = NULL, success_at = ?, last_attempt_at = ?, last_attempt_ts = ? "
        "WHERE account_id = ? AND friend_id = ? AND day = ?",
        (
            STATUS_SUCCESS,
            message_summary,
            now_iso(),
            now_iso(),
            time.time(),
            account_id,
            friend_id,
            day,
        ),
    )
    conn.commit()


def mark_failure(
    conn: sqlite3.Connection,
    account_id: int,
    friend_id: int,
    day: str,
    error: str,
    *,
    uncertain: bool = False,
) -> None:
    row = conn.execute(
        "SELECT status FROM spark_days WHERE account_id = ? AND friend_id = ? AND day = ?",
        (account_id, friend_id, day),
    ).fetchone()
    if row is not None and row["status"] == STATUS_SUCCESS:
        # 补发失败不能把当天已成功的记录降级。
        conn.execute(
            "UPDATE spark_days SET last_error = ?, last_attempt_at = ?, last_attempt_ts = ? "
            "WHERE account_id = ? AND friend_id = ? AND day = ?",
            (error, now_iso(), time.time(), account_id, friend_id, day),
        )
    else:
        conn.execute(
            "UPDATE spark_days SET status = ?, last_error = ?, last_attempt_at = ?, last_attempt_ts = ? "
            "WHERE account_id = ? AND friend_id = ? AND day = ?",
            (
                STATUS_UNCERTAIN if uncertain else STATUS_FAILED,
                error,
                now_iso(),
                time.time(),
                account_id,
                friend_id,
                day,
            ),
        )
    conn.commit()


def today_rows(conn: sqlite3.Connection, account_id: int, day: str) -> dict[int, sqlite3.Row]:
    rows = conn.execute(
        "SELECT * FROM spark_days WHERE account_id = ? AND day = ?",
        (account_id, day),
    ).fetchall()
    return {row["friend_id"]: row for row in rows}


def streaks(conn: sqlite3.Connection, account_id: int, timezone: str, limit_days: int = 400) -> dict[int, int]:
    """每位好友当前连续火花天数（最后一天是今天或昨天才算连续）。"""
    rows = conn.execute(
        "SELECT friend_id, day FROM spark_days WHERE account_id = ? AND status = ? "
        "ORDER BY day DESC LIMIT ?",
        (account_id, STATUS_SUCCESS, limit_days * 200),
    ).fetchall()
    by_friend: dict[int, set[str]] = {}
    for row in rows:
        by_friend.setdefault(row["friend_id"], set()).add(row["day"])
    if not by_friend:
        return {}

    today = date.fromisoformat(today_str(timezone))
    yesterday = today - timedelta(days=1)
    result: dict[int, int] = {}
    for friend_id, days in by_friend.items():
        cursor = today if today.isoformat() in days else yesterday
        if cursor.isoformat() not in days:
            result[friend_id] = 0
            continue
        streak = 0
        while cursor.isoformat() in days and streak < limit_days:
            streak += 1
            cursor -= timedelta(days=1)
        result[friend_id] = streak
    return result


def history(conn: sqlite3.Connection, days: int = 30, account_id: int | None = None) -> list[dict]:
    cutoff = (datetime.now() - timedelta(days=max(1, days))).date().isoformat()
    query = (
        "SELECT s.day, s.account_id, a.name AS account_name, s.friend_name, s.status, "
        "s.last_message, s.last_error, s.sent_count, s.attempts, s.last_attempt_at, s.success_at "
        "FROM spark_days s LEFT JOIN accounts a ON a.id = s.account_id "
        "WHERE s.day >= ?"
    )
    params: list = [cutoff]
    if account_id is not None:
        query += " AND s.account_id = ?"
        params.append(account_id)
    query += " ORDER BY s.day DESC, s.last_attempt_at DESC"
    return [dict(row) for row in conn.execute(query, params).fetchall()]


def needs_spark_ids(conn: sqlite3.Connection, day: str, max_attempts: int) -> set[int]:
    """今天还值得再试的好友 id 集合（供调度器判断是否要自动补跑）。"""
    rows = conn.execute(
        """
        SELECT f.id,
               COALESCE(s.status, '') AS status,
               COALESCE(s.attempts, 0) AS attempts
        FROM friends f
        JOIN accounts a ON a.id = f.account_id
        LEFT JOIN spark_days s
               ON s.account_id = f.account_id AND s.friend_id = f.id AND s.day = ?
        WHERE f.enabled = 1 AND a.enabled = 1
        """,
        (day,),
    ).fetchall()
    needs = set()
    for row in rows:
        if row["status"] == STATUS_SUCCESS:
            continue
        if row["attempts"] >= max_attempts:
            continue
        needs.add(row["id"])
    return needs


def prune(conn: sqlite3.Connection, keep_days: int = 120, keep_runs: int = 200) -> None:
    cutoff = (datetime.now() - timedelta(days=keep_days)).date().isoformat()
    conn.execute("DELETE FROM spark_days WHERE day < ?", (cutoff,))
    conn.execute(
        "DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT ?)",
        (keep_runs,),
    )
    conn.commit()


def start_run(conn: sqlite3.Connection, trigger: str) -> int:
    cursor = conn.execute(
        "INSERT INTO runs(trigger, started_at, status) VALUES(?, ?, 'running')",
        (trigger, now_iso()),
    )
    conn.commit()
    return int(cursor.lastrowid)


def finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    status: str,
    ok: int,
    failed: int,
    skipped: int,
    error: str | None = None,
) -> None:
    conn.execute(
        "UPDATE runs SET finished_at = ?, status = ?, ok = ?, failed = ?, skipped = ?, error = ? "
        "WHERE id = ?",
        (now_iso(), status, ok, failed, skipped, error, run_id),
    )
    conn.commit()
