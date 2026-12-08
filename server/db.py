"""SQLite 存储：账号、好友、消息、火花记录与设置。"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("SPARKFIRE_DATA") or (BASE_DIR / "data"))
DB_PATH = DATA_DIR / "sparkfire.db"
ACCOUNTS_DIR = DATA_DIR / "accounts"
UPLOADS_DIR = DATA_DIR / "uploads"
LOGS_DIR = DATA_DIR / "logs"

DEFAULT_SETTINGS = {
    "schedule_time": "09:00",
    "cutoff_time": "23:30",
    "auto_enabled": "1",
    "min_interval": "45",
    "max_interval": "51",
    "max_attempts": "3",
    "retry_backoff_minutes": "30",
    "show_browser": "1",
    "timezone": "Asia/Shanghai",
    "bionic_enabled": "1",
    "radar_enabled": "1",
    "ddns_enabled": "0",
    # DDNS 区域与域名请在面板「设置」里填写，或在此填入你自己的 Cloudflare 区域
    "ddns_zone": "",
    "ddns_domain": "",
    "ddns_token": "",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    state_file TEXT,
    logged_in INTEGER NOT NULL DEFAULT 0,
    last_check_at TEXT,
    last_check_error TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS friends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    note TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    UNIQUE(account_id, name)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    friend_id INTEGER NOT NULL REFERENCES friends(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('text', 'sticker', 'image')),
    content TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);

-- 唯一键火花记录：账号 + 好友 + 日期，一天一条，成功即锁定。
CREATE TABLE IF NOT EXISTS spark_days (
    account_id INTEGER NOT NULL,
    friend_id INTEGER NOT NULL,
    friend_name TEXT NOT NULL,
    day TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    sent_count INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_message TEXT,
    last_error TEXT,
    first_attempt_at TEXT,
    last_attempt_at TEXT,
    last_attempt_ts REAL,
    success_at TEXT,
    PRIMARY KEY (account_id, friend_id, day)
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trigger TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    ok INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    error TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_spark_days_day ON spark_days(day);
CREATE INDEX IF NOT EXISTS idx_messages_friend ON messages(friend_id);
"""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


def init_db() -> None:
    for directory in (DATA_DIR, ACCOUNTS_DIR, UPLOADS_DIR, LOGS_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value))
        conn.commit()


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()


def settings_dict(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {row["key"]: row["value"] for row in rows}


def today_str(timezone: str) -> str:
    return datetime.now(ZoneInfo(timezone)).date().isoformat()
