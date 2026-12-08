"""自动补跑调度器：在每天设定窗口内，按退避间隔重试未成功的好友。"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import server.db as db
import server.store as store
from server.runner import RunBusy, SparkRunner

LOGGER = logging.getLogger("sparkfire")

TICK_SECONDS = 20


class AutoScheduler:
    def __init__(self, runner: SparkRunner) -> None:
        self.runner = runner
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    async def _loop(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                LOGGER.exception("调度检查失败")
            await asyncio.sleep(TICK_SECONDS)

    async def tick(self) -> None:
        if self.runner.is_running():
            return
        conn = db.connect()
        try:
            settings = db.settings_dict(conn)
            if settings.get("auto_enabled") != "1":
                return
            tz = settings.get("timezone", "Asia/Shanghai")
            now = datetime.now(ZoneInfo(tz))
            start = _parse_clock(settings.get("schedule_time", "09:00"), default="09:00")
            cutoff = _parse_clock(settings.get("cutoff_time", "23:30"), default="23:30")
            if not (start <= now.time() <= cutoff):
                return
            max_attempts = int(settings.get("max_attempts", "3") or 3)
            day = now.date().isoformat()
            if not store.needs_spark_ids(conn, day, max_attempts):
                return
            backoff_seconds = int(settings.get("retry_backoff_minutes", "30") or 30) * 60
            try:
                last_attempt = float(settings.get("auto_last_attempt_ts", "0") or 0)
            except ValueError:
                last_attempt = 0.0
            if time.time() - last_attempt < backoff_seconds:
                return
            db.set_setting(conn, "auto_last_attempt_ts", f"{time.time():.0f}")
            try:
                await self.runner.run(trigger="auto")
            except RunBusy:
                pass
        finally:
            conn.close()


def _parse_clock(value: str, default: str):
    for candidate in (value, default):
        try:
            return datetime.strptime(candidate.strip(), "%H:%M").time()
        except (ValueError, AttributeError):
            continue
    return datetime.strptime("09:00", "%H:%M").time()


def schedule_info() -> dict:
    conn = db.connect()
    try:
        settings = db.settings_dict(conn)
        tz = settings.get("timezone", "Asia/Shanghai")
        now = datetime.now(ZoneInfo(tz))
        start = _parse_clock(settings.get("schedule_time", "09:00"), "09:00")
        cutoff = _parse_clock(settings.get("cutoff_time", "23:30"), "23:30")
        day = now.date().isoformat()
        max_attempts = int(settings.get("max_attempts", "3") or 3)
        pending = len(store.needs_spark_ids(conn, day, max_attempts))
        try:
            last_attempt = float(settings.get("auto_last_attempt_ts", "0") or 0)
        except ValueError:
            last_attempt = 0.0
        backoff_seconds = int(settings.get("retry_backoff_minutes", "30") or 30) * 60
        retry_at = None
        if last_attempt > 0 and pending:
            retry_at = datetime.fromtimestamp(last_attempt + backoff_seconds).strftime("%H:%M")
        return {
            "auto_enabled": settings.get("auto_enabled") == "1",
            "schedule_time": settings.get("schedule_time", "09:00"),
            "cutoff_time": settings.get("cutoff_time", "23:30"),
            "in_window": start <= now.time() <= cutoff,
            "pending": pending,
            "next_retry_at": retry_at,
            "timezone": tz,
        }
    finally:
        conn.close()
