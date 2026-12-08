"""浏览器会话层：基于 Playwright 打开抖音私信页。

核心逻辑改编自 github.com/unmev/douyin-auto-fire（PolyForm Noncommercial 1.0.0），
保留其登录检测、风控识别与搜索框慢渲染重试策略。
"""
from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import urlsplit, urlunsplit

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from engine.selectors import (
    DOUYIN_CHAT_URL,
    LOGIN_MARKERS,
    LOGIN_REQUIRED_MARKERS,
    RISK_MARKERS,
    SEARCH_INPUTS,
)

LOGGER = logging.getLogger("sparkfire")

DOUYIN_HOME_URL = "https://www.douyin.com/"
LOGIN_COOKIE_NAMES = ("sessionid", "sid_tt")


class AuthenticationError(RuntimeError):
    pass


class RiskControlError(RuntimeError):
    pass


class SearchBoxNotReadyError(RuntimeError):
    """私信页已打开但搜索框未就绪；说明渲染慢，而非登录失效。"""


SEARCH_BOX_RETRIES = 3
_SEARCH_RETRY_DELAY_MS = 1_500


@dataclass
class BrowserSession:
    page: Page
    context: BrowserContext
    browser: Browser


@asynccontextmanager
async def open_session(
    storage_state_path: Path | None,
    headless: bool = False,
    viewport: tuple[int, int] = (1440, 1000),
) -> AsyncIterator[BrowserSession]:
    playwright: Playwright | None = None
    browser: Browser | None = None
    context: BrowserContext | None = None
    try:
        playwright = await async_playwright().start()
        launch_args = chromium_launch_args(headless)
        browser = await playwright.chromium.launch(**launch_args)
        context_args: dict[str, Any] = {
            "viewport": {"width": viewport[0], "height": viewport[1]},
            "locale": "zh-CN",
        }
        if storage_state_path and Path(storage_state_path).is_file():
            context_args["storage_state"] = str(storage_state_path)
        context = await browser.new_context(**context_args)
        page = await context.new_page()
        yield BrowserSession(page=page, context=context, browser=browser)
    finally:
        if context:
            try:
                await context.close()
            except Exception:
                pass
        if browser:
            try:
                await browser.close()
            except Exception:
                pass
        if playwright:
            await playwright.stop()


def chromium_launch_args(headless: bool) -> dict[str, Any]:
    """统一的 Chromium 启动参数。

    SPARKFIRE_NO_SANDBOX=1 时关闭沙箱：部分服务器发行版
    （Ubuntu 24.04 等限制非特权 user namespace）下非 root 用户无法启用沙箱。
    """
    args: dict[str, Any] = {"headless": headless}
    executable = os.environ.get("SPARKFIRE_CHROMIUM")
    if executable:
        args["executable_path"] = executable
    if os.environ.get("SPARKFIRE_NO_SANDBOX") == "1":
        # --disable-dev-shm-usage：容器 /dev/shm 很小时避免渲染进程崩溃（手机 proot 环境必需）。
        args["args"] = ["--no-sandbox", "--disable-dev-shm-usage"]
    return args


async def save_storage_state(context: BrowserContext, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    await context.storage_state(path=str(temporary))
    temporary.replace(path)


async def verify_login(page: Page, timeout_ms: int = 15_000) -> None:
    if await _any_visible(page, RISK_MARKERS, timeout_ms=2_000):
        raise RiskControlError("抖音要求进行安全验证，任务已停止")
    if await _any_visible(page, LOGIN_REQUIRED_MARKERS, timeout_ms=2_000):
        raise AuthenticationError("抖音登录状态已失效")
    if not await _any_visible(page, LOGIN_MARKERS, timeout_ms=timeout_ms):
        raise AuthenticationError("未检测到抖音私信页面，登录状态可能失效或页面结构已变化")


async def open_private_messages(page: Page, timeout_ms: int = 15_000) -> None:
    await page.goto(DOUYIN_CHAT_URL, wait_until="domcontentloaded", timeout=45_000)
    if await _any_visible(page, RISK_MARKERS, timeout_ms=2_000):
        raise RiskControlError("抖音私信页面要求进行安全验证，任务已停止")
    if await _any_visible(page, LOGIN_REQUIRED_MARKERS, timeout_ms=2_000):
        raise AuthenticationError("进入抖音私信页面后登录状态失效")

    for attempt in range(1, SEARCH_BOX_RETRIES + 1):
        matched = await _first_visible_selector(page, SEARCH_INPUTS, timeout_ms)
        if matched is not None:
            LOGGER.info("检测到好友搜索框: selector=%s, 第 %d 次尝试", matched, attempt)
            await page.wait_for_timeout(3_000)
            return
        if await _any_visible(page, RISK_MARKERS, timeout_ms=2_000):
            raise RiskControlError("抖音私信页面要求进行安全验证，任务已停止")
        if await _any_visible(page, LOGIN_REQUIRED_MARKERS, timeout_ms=2_000):
            raise AuthenticationError("进入抖音私信页面后登录状态失效")
        if attempt < SEARCH_BOX_RETRIES:
            LOGGER.warning("未检测到好友搜索框，第 %d/%d 次尝试，准备重试", attempt, SEARCH_BOX_RETRIES)
            if attempt == 1:
                try:
                    await page.reload(wait_until="domcontentloaded", timeout=45_000)
                except Exception:
                    await page.goto(DOUYIN_CHAT_URL, wait_until="domcontentloaded", timeout=45_000)
            else:
                await page.wait_for_timeout(_SEARCH_RETRY_DELAY_MS)

    diagnostic = await _collect_safe_diagnostic(page)
    LOGGER.error("多次重试后仍未检测到好友搜索框，页面安全诊断:\n%s", diagnostic)
    raise SearchBoxNotReadyError(f"私信页面已打开，但搜索框在 {SEARCH_BOX_RETRIES} 次重试后仍未就绪")


async def detect_logged_in(context: BrowserContext) -> bool:
    try:
        cookies = await context.cookies(DOUYIN_HOME_URL)
    except Exception:
        return False
    values = {cookie.get("name"): cookie.get("value") for cookie in cookies}
    return any(values.get(name) for name in LOGIN_COOKIE_NAMES)


async def _any_visible(page: Page, selectors: tuple[str, ...], timeout_ms: int) -> bool:
    per_selector = max(250, timeout_ms // max(1, len(selectors)))
    for selector in selectors:
        try:
            await page.locator(selector).first.wait_for(state="visible", timeout=per_selector)
            return True
        except Exception:
            continue
    return False


async def _first_visible_selector(page: Page, selectors: tuple[str, ...], timeout_ms: int) -> str | None:
    per_selector = max(250, timeout_ms // max(1, len(selectors)))
    for selector in selectors:
        try:
            await page.locator(selector).first.wait_for(state="visible", timeout=per_selector)
            return selector
        except Exception:
            continue
    return None


# 只收集白名单属性，绝不读取页面文本/消息内容，诊断日志不会泄露隐私。
_DOM_SNAPSHOT_JS = """() => {
  const attrs = el => ({
    tag: el.tagName.toLowerCase(),
    type: el.getAttribute('type'),
    placeholder: el.getAttribute('placeholder'),
    role: el.getAttribute('role'),
    aria_label: el.getAttribute('aria-label'),
  });
  return {
    inputs: Array.from(document.querySelectorAll('input')).map(attrs),
    textareas: Array.from(document.querySelectorAll('textarea')).map(attrs),
    contenteditable_count: document.querySelectorAll('[contenteditable="true"]').length,
    role_textbox_count: document.querySelectorAll('[role="textbox"]').length,
  };
}"""

_SAFE_ELEMENT_KEYS = ("tag", "type", "placeholder", "role", "aria_label")


async def _collect_safe_diagnostic(page: Page) -> str:
    url = _safe_url(page.url)
    try:
        title = (await page.title()).strip()
    except Exception:
        title = ""
    try:
        snapshot = await page.evaluate(_DOM_SNAPSHOT_JS) or {}
    except Exception:
        snapshot = {}
    inputs = [{key: item.get(key) for key in _SAFE_ELEMENT_KEYS} for item in snapshot.get("inputs", []) if isinstance(item, dict)]
    textareas = [{key: item.get(key) for key in _SAFE_ELEMENT_KEYS} for item in snapshot.get("textareas", []) if isinstance(item, dict)]
    return "\n".join(
        [
            f"url={url}",
            f"title={title}",
            f"inputs={json.dumps(inputs, ensure_ascii=False)}",
            f"textareas={json.dumps(textareas, ensure_ascii=False)}",
        ]
    )


def _safe_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return ""
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def normalize_cookie_list(cookies: list[Any]) -> dict[str, Any]:
    """把浏览器扩展导出的 Cookie 数组转换为 Playwright storage_state。"""
    normalized = []
    for index, cookie in enumerate(cookies):
        if not isinstance(cookie, dict):
            raise ValueError(f"cookies[{index}] 必须是对象")
        name = cookie.get("name")
        value = cookie.get("value")
        domain = cookie.get("domain")
        if name == "":
            continue
        if not isinstance(name, str) or not isinstance(value, str):
            raise ValueError(f"cookies[{index}] 缺少有效的 name 或 value")
        if not isinstance(domain, str) or not domain:
            raise ValueError(f"cookies[{index}] 缺少有效的 domain")
        expires = cookie.get("expires", cookie.get("expirationDate", -1))
        if cookie.get("session") is True:
            expires = -1
        if isinstance(expires, bool) or not isinstance(expires, (int, float)):
            expires = -1
        normalized.append(
            {
                "name": name,
                "value": value,
                "domain": domain,
                "path": cookie.get("path") if isinstance(cookie.get("path"), str) else "/",
                "expires": expires,
                "httpOnly": bool(cookie.get("httpOnly", False)),
                "secure": bool(cookie.get("secure", False)),
                "sameSite": _normalize_same_site(cookie.get("sameSite")),
            }
        )
    if not normalized:
        raise ValueError("Cookie 列表为空")
    return {"cookies": normalized, "origins": []}


def _normalize_same_site(value: Any) -> str:
    mapping = {"strict": "Strict", "lax": "Lax", "none": "None", "no_restriction": "None"}
    return mapping.get(str(value).lower(), "Lax")
