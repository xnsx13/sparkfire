"""公网直连：把手机当前的公网 IPv6 自动写进 Cloudflare 域名的 AAAA 解析（DNS only，无中转）。

朋友的浏览器按域名直连手机 8899 端口。IPv6 前缀会随路由器重启变化，
本模块每 2 分钟检查一次，发现地址变化就更新解析；解析记录 TTL 60 秒。
"""
from __future__ import annotations

import asyncio
import json
import logging
import urllib.error
import urllib.parse
import urllib.request

import server.db as db

LOGGER = logging.getLogger("sparkfire")

CF_API = "https://api.cloudflare.com/client/v4"
CHECK_SECONDS = 120
TTL = 60
DEV_PREFERENCE = ("wlan0", "wlan1", "eth0", "ap0", "swlan0")

STATE: dict[str, object] = {
    "status": "idle",          # idle / disabled / not_configured / ok / updated / error
    "current_ipv6": "",
    "record_ipv6": "",
    "last_check_at": "",
    "last_ok_at": "",
    "last_error": "",
    "changes": 0,
}

_task: asyncio.Task | None = None


def _sorted_ipv6s() -> list[tuple[str, str]]:
    """从 /proc/net/if_inet6 读取全局公网 IPv6，稳定地址优先，常用网卡优先。"""
    items: list[tuple[int, int, str, str]] = []
    try:
        with open("/proc/net/if_inet6", "r", encoding="ascii") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 6:
                    continue
                addr_hex, _idx, _plen, scope, flags, dev = parts[:6]
                if scope != "00":
                    continue
                try:
                    flags_i = int(flags, 16)
                except ValueError:
                    continue
                if flags_i & 0x08 or flags_i & 0x20 or flags_i & 0x40:  # dadfailed / deprecated / tentative
                    continue
                first = int(addr_hex[:2], 16)
                if not 0x20 <= first <= 0x3F:  # 只认 2000::/3 全球单播
                    continue
                addr = ":".join(addr_hex[i:i + 4] for i in range(0, 32, 4)).lower()
                dev_rank = DEV_PREFERENCE.index(dev) if dev in DEV_PREFERENCE else len(DEV_PREFERENCE)
                stable = 0 if (flags_i & 0x01) == 0 else 1  # 0x01 = temporary，宁可要稳定地址
                items.append((dev_rank, stable, dev, addr))
    except OSError:
        return []
    items.sort()
    return [(dev, addr) for _r, _s, dev, addr in items]


def current_ipv6s() -> list[dict]:
    return [{"dev": dev, "addr": addr} for dev, addr in _sorted_ipv6s()]


def _cf_request(path: str, token: str, method: str = "GET", body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        CF_API + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            payload = json.loads(exc.read().decode("utf-8"))
            errors = payload.get("errors") or []
            detail = "; ".join(str(e.get("message", "")) for e in errors if isinstance(e, dict))
        except Exception:
            pass
        raise RuntimeError(f"Cloudflare {method} {path} HTTP {exc.code} {detail}".strip())
    except urllib.error.URLError as exc:
        raise RuntimeError(f"连不上 Cloudflare：{exc.reason}")
    if not payload.get("success"):
        errors = payload.get("errors") or []
        detail = "; ".join(str(e.get("message", "")) for e in errors if isinstance(e, dict))
        raise RuntimeError(f"Cloudflare 返回失败：{detail or payload}")
    return payload


def sync_once() -> dict:
    """读设置并执行一次同步。返回 {ok, changed, ip, error}。"""
    conn = db.connect()
    try:
        cfg = db.settings_dict(conn)
    finally:
        conn.close()
    zone = (cfg.get("ddns_zone") or "").strip().lower()
    domain = (cfg.get("ddns_domain") or "").strip().lower()
    token = (cfg.get("ddns_token") or "").strip()
    STATE["last_check_at"] = db.now_iso()
    if not (zone and domain and token):
        STATE["status"] = "not_configured"
        return {"ok": False, "changed": False, "error": "未配置域名或 API 令牌"}
    pairs = _sorted_ipv6s()
    if not pairs:
        STATE["status"] = "error"
        STATE["last_error"] = "手机当前没有公网 IPv6（请确认路由器已开启 IPv6）"
        return {"ok": False, "changed": False, "error": STATE["last_error"]}
    ip = pairs[0][1]
    STATE["current_ipv6"] = ip
    try:
        zone_q = urllib.parse.quote(zone)
        zones = _cf_request(f"/zones?name={zone_q}", token)
        zone_id = ""
        for item in zones.get("result") or []:
            if item.get("name", "").lower() == zone:
                zone_id = item.get("id", "")
                break
        if not zone_id:
            raise RuntimeError(f"Cloudflare 里找不到域名「{zone}」，请检查根域和令牌权限")
        domain_q = urllib.parse.quote(domain)
        records = _cf_request(
            f"/zones/{zone_id}/dns_records?type=AAAA&name={domain_q}", token
        ).get("result") or []
        record = records[0] if records else None
        changed = False
        if record and record.get("content", "").lower() == ip:
            STATE["record_ipv6"] = ip
        else:
            body = {"type": "AAAA", "name": domain, "content": ip, "ttl": TTL, "proxied": False}
            if record:
                _cf_request(f"/zones/{zone_id}/dns_records/{record['id']}", token, "PUT", body)
            else:
                _cf_request(f"/zones/{zone_id}/dns_records", token, "POST", body)
            STATE["record_ipv6"] = ip
            changed = True
        STATE["status"] = "updated" if changed else "ok"
        STATE["last_ok_at"] = db.now_iso()
        STATE["last_error"] = ""
        if changed:
            STATE["changes"] = int(STATE["changes"]) + 1
            LOGGER.info("DDNS 已更新：%s → %s", domain, ip)
        return {"ok": True, "changed": changed, "ip": ip, "error": ""}
    except Exception as exc:
        STATE["status"] = "error"
        STATE["last_error"] = str(exc)
        LOGGER.warning("DDNS 同步失败：%s", exc)
        return {"ok": False, "changed": False, "ip": ip, "error": str(exc)}


async def _loop() -> None:
    while True:
        try:
            conn = db.connect()
            try:
                enabled = db.settings_dict(conn).get("ddns_enabled") == "1"
            finally:
                conn.close()
            if enabled:
                await asyncio.to_thread(sync_once)
            else:
                STATE["status"] = "disabled"
        except Exception:
            LOGGER.exception("DDNS 检查失败")
        await asyncio.sleep(CHECK_SECONDS)


def start() -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop())


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except (asyncio.CancelledError, Exception):
            pass
        _task = None
