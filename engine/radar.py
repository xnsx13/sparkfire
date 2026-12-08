"""安全验证雷达：扫描验证码 / 风控弹窗，命中立即中止并记录告警。

思路来自开源项目 DouyinSparkAssistant 的「安全验证雷达」：在关键节点读取页面
文本与验证控件，一旦发现抖音弹出安全验证（滑块、身份验证、频率限制等），
立即中止当前账号任务，避免在受控状态下继续操作放大风控。
"""
from __future__ import annotations

import time
from copy import deepcopy

from engine.browser import AuthenticationError, RiskControlError

_RISK_WORDS = (
    "请完成验证", "安全验证", "完成验证", "身份验证", "验证身份",
    "拖动滑块", "向右拖动", "滑块",
    "操作频繁", "访问过于频繁", "请求过于频繁", "系统繁忙", "稍后再试",
    "验证码发送太频繁", "环境异常", "网络环境异常", "账号异常", "异常流量",
)
_AUTH_WORDS = (
    "扫码登录", "验证码登录", "登录后免费畅享高清视频", "一键登录",
)
_RADAR_SELECTORS = (
    '[class*="secsdk-captcha"]',
    'iframe[src*="captcha"]',
    'iframe[src*="verify"]',
    '[class*="captcha-verify"]',
    '[class*="captcha_verify"]',
    '[id*="captcha-verify"]',
)

STATE = {
    "enabled": True,
    "scans": 0,
    "last_scan_at": None,
    "last_hit": None,
    "hits": [],
}


def set_enabled(value: bool) -> None:
    STATE["enabled"] = bool(value)


def snapshot() -> dict:
    return deepcopy(STATE)


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


async def scan(page) -> tuple[str, str] | None:
    """返回 (kind, label)：kind=risk/auth；无命中返回 None。"""
    for selector in _RADAR_SELECTORS:
        marker = page.locator(selector).first
        try:
            if await marker.count() and await marker.is_visible():
                return "risk", "验证码弹窗"
        except Exception:
            continue
    try:
        text = await page.evaluate("() => (document.body ? document.body.innerText : '') || ''")
    except Exception:
        text = ""
    for word in _RISK_WORDS:
        if word in text:
            return "risk", word
    for word in _AUTH_WORDS:
        if word in text:
            return "auth", word
    return None


async def check(page, stage: str) -> None:
    """发射一次雷达扫描；命中则抛出对应异常中止任务。"""
    STATE["scans"] += 1
    STATE["last_scan_at"] = _now()
    if not STATE["enabled"]:
        return
    hit = await scan(page)
    if hit is None:
        return
    kind, label = hit
    entry = {"at": STATE["last_scan_at"], "kind": kind, "label": label, "stage": stage}
    STATE["last_hit"] = entry
    STATE["hits"].append(entry)
    del STATE["hits"][:-20]
    if kind == "auth":
        raise AuthenticationError(
            f"安全验证雷达：检测到「{label}」（{stage}），登录态已失效，请重新扫码登录"
        )
    raise RiskControlError(
        f"安全验证雷达：检测到「{label}」（{stage}），已立即中止本账号任务，请在「实时画面」中人工完成验证"
    )
