"""唯一键状态机单元测试：不依赖网络与浏览器。

用法: H:/Python313/python.exe scripts/test_store.py
"""
from __future__ import annotations

import sqlite3
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import server.store as store
from server.db import SCHEMA

PASSED = []
FAILED = []


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASSED if ok else FAILED).append(name)
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))


def make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def make_account(conn: sqlite3.Connection, name: str = "号A") -> int:
    cur = conn.execute("INSERT INTO accounts(name, enabled, created_at) VALUES(?, 1, '2026-12-05T00:00:00+08:00')", (name,))
    conn.commit()
    return int(cur.lastrowid)


def make_friend(conn: sqlite3.Connection, account_id: int, name: str) -> int:
    cur = conn.execute(
        "INSERT INTO friends(account_id, name, note, enabled, created_at) VALUES(?, ?, '', 1, '2026-12-05T00:00:00+08:00')",
        (account_id, name),
    )
    conn.commit()
    return int(cur.lastrowid)


def row(conn, account_id, friend_id, day):
    return conn.execute(
        "SELECT * FROM spark_days WHERE account_id=? AND friend_id=? AND day=?",
        (account_id, friend_id, day),
    ).fetchone()


def backdate(conn, account_id, friend_id, day, seconds: int) -> None:
    conn.execute(
        "UPDATE spark_days SET last_attempt_ts = ? WHERE account_id=? AND friend_id=? AND day=?",
        (time.time() - seconds, account_id, friend_id, day),
    )
    conn.commit()


def main() -> int:
    conn = make_conn()
    acc = make_account(conn)
    f1 = make_friend(conn, acc, "张三")
    day = "2026-12-05"

    # 1. 首次 claim 允许
    c = store.claim(conn, acc, f1, "张三", day)
    check("首次 claim 允许", c.allowed and c.attempts == 1 and c.status == store.STATUS_PENDING, str(c))

    # 2. pending 且未到退避 → 拒绝
    c = store.claim(conn, acc, f1, "张三", day, backoff_minutes=30)
    check("pending 退避内拒绝", not c.allowed and c.reason == "backoff", str(c))

    # 3. 标记成功 → 当天锁定
    store.mark_success(conn, acc, f1, day, "晚上好")
    c = store.claim(conn, acc, f1, "张三", day)
    check("成功后当天锁定", not c.allowed and c.reason == "done", str(c))
    r = row(conn, acc, f1, day)
    check("成功记录 sent_count=1", r["sent_count"] == 1 and r["status"] == store.STATUS_SUCCESS, dict(r))

    # 4. 补发成功后失败不降级
    c = store.claim(conn, acc, f1, "张三", day, force=True)
    check("force 补发允许", c.allowed, str(c))
    store.mark_failure(conn, acc, f1, day, "补发失败")
    r = row(conn, acc, f1, day)
    check("补发失败不降级", r["status"] == store.STATUS_SUCCESS and r["last_error"] == "补发失败", dict(r))

    # 5. 失败 → 退避后重试；次数用尽 → exhausted
    f2 = make_friend(conn, acc, "李四")
    c = store.claim(conn, acc, f2, "李四", day)
    check("李四首次 claim", c.allowed, str(c))
    store.mark_failure(conn, acc, f2, day, "找不到好友")
    c = store.claim(conn, acc, f2, "李四", day, backoff_minutes=30)
    check("失败后退避内拒绝", not c.allowed and c.reason == "backoff", str(c))
    backdate(conn, acc, f2, day, 31 * 60)
    c = store.claim(conn, acc, f2, "李四", day, backoff_minutes=30, max_attempts=3)
    check("退避后重试允许 attempt=2", c.allowed and c.attempts == 2, str(c))
    store.mark_failure(conn, acc, f2, day, "找不到好友")
    backdate(conn, acc, f2, day, 31 * 60)
    c = store.claim(conn, acc, f2, "李四", day, backoff_minutes=30, max_attempts=3)
    check("第 3 次尝试允许", c.allowed and c.attempts == 3, str(c))
    store.mark_failure(conn, acc, f2, day, "找不到好友")
    backdate(conn, acc, f2, day, 31 * 60)
    c = store.claim(conn, acc, f2, "李四", day, backoff_minutes=30, max_attempts=3)
    check("次数用尽 exhausted", not c.allowed and c.reason == "exhausted", str(c))

    # 6. 崩溃遗留 pending：15 分钟后可重试（退避小于 grace 时以退避为准；这里退避设为 5 分钟）
    f3 = make_friend(conn, acc, "王五")
    c = store.claim(conn, acc, f3, "王五", day)
    check("王五首次 claim", c.allowed, str(c))
    backdate(conn, acc, f3, day, store.IN_FLIGHT_GRACE_SECONDS + 1)
    c = store.claim(conn, acc, f3, "王五", day, backoff_minutes=5)
    check("崩溃遗留 pending 可重试", c.allowed, str(c))

    # 7. 不同日期、不同账号互不影响（唯一键粒度）
    c = store.claim(conn, acc, f1, "张三", "2026-12-06")
    check("新的一天重新可 claim", c.allowed, str(c))
    acc2 = make_account(conn, "号B")
    c = store.claim(conn, acc2, f1, "张三", day)
    check("同好友不同账号互不影响", c.allowed, str(c))

    # 8. 连续天数：昨天+前天成功 → streak=2（今天还没发）
    f4 = make_friend(conn, acc, "赵六")
    for d in ("2026-12-03", "2026-12-04"):
        store.claim(conn, acc, f4, "赵六", d)
        store.mark_success(conn, acc, f4, d, "hi")
    st = store.streaks(conn, acc, "Asia/Shanghai")
    check("streak 计算=2", st.get(f4) == 2, str(st))

    # 9. needs_spark_ids：李四次数用尽不再需要，张三今天成功不需要
    needs = store.needs_spark_ids(conn, day, max_attempts=3)
    check("needs 排除已成功", f1 not in needs, str(needs))
    check("needs 排除次数用尽", f2 not in needs, str(needs))
    check("needs 包含王五", f3 in needs, str(needs))

    # 10. today_rows
    rows = store.today_rows(conn, acc, day)
    check("today_rows 返回当天记录", f1 in rows and f3 in rows, str(list(rows)))

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("失败项:", ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
