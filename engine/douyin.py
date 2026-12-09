"""改编自 github.com/unmev/douyin-auto-fire（PolyForm Noncommercial 1.0.0）。

仅供个人非商业用途；原版权归原作者所有，详见项目根目录 LICENSE。
"""
from __future__ import annotations

import asyncio
import random
import re
import unicodedata

from playwright.async_api import Locator, Page

import engine.bionic as bionic
from engine.browser import open_private_messages
from engine.selectors import CHAT_PANEL_MARKERS, MESSAGE_INPUTS, SEARCH_INPUTS


class PageOperationError(RuntimeError):
    pass


RETRY_DELAY_MS = 3_000

# 会话列表是虚拟化渲染的：DOM 里只有屏内十几行，往下滚才会加载更多。
# 从第一个会话行向上找到可滚动的列表容器，按步长滚动并返回是否还能继续。
_SCROLL_CONVERSATION_JS = """(step) => {
  const rows = document.querySelectorAll('[data-e2e="conversation-item"], [class*="conversationConversationItem"]');
  if (!rows.length) return {ok: false, reason: 'no-rows'};
  let el = rows[0].parentElement;
  while (el && el !== document.body) {
    const style = window.getComputedStyle(el);
    if (el.scrollHeight > el.clientHeight + 40 && /(auto|scroll)/.test(style.overflowY)) break;
    el = el.parentElement;
  }
  if (!el || el === document.body) return {ok: false, reason: 'no-scroller'};
  const before = el.scrollTop;
  el.scrollTop = Math.min(el.scrollTop + step, el.scrollHeight - el.clientHeight);
  el.dispatchEvent(new Event('scroll', {bubbles: true}));
  return {ok: el.scrollTop !== before, top: el.scrollTop, max: el.scrollHeight - el.clientHeight};
}"""


class DouyinChat:
    def __init__(
        self,
        page: Page,
        timeout_ms: int = 15_000,
        confirm_timeout_ms: int = 20_000,
    ) -> None:
        self.page = page
        self.timeout_ms = timeout_ms
        self.confirm_timeout_ms = confirm_timeout_ms

    async def open_target(self, name: str, retries: int = 1) -> None:
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                await self._open_target_once(name)
                return
            except Exception as exc:
                last_error = exc
                if attempt < retries:
                    await self.page.wait_for_timeout(RETRY_DELAY_MS)
        if last_error is not None:
            raise last_error
        raise PageOperationError("打开聊天失败")

    async def _open_target_once(self, name: str) -> None:
        # 主路由：直接点左侧最近会话里的目标行，绕开搜索面板与「发消息」按钮
        # （该按钮在 SPA 卡顿时经常点了没反应，是当前最常见的故障点）。
        if await self._click_conversation_row(name):
            return
        await self._search_and_click(name)
        try:
            await self._confirm_opened(name)
            return
        except PageOperationError:
            # 搜索路由也失效：整页重载（带搜索框重试与风控检测）后再试一轮。
            await open_private_messages(self.page)
            if await self._click_conversation_row(name):
                return
            await self._search_and_click(name)
            await self._confirm_opened(name)

    async def _click_conversation_row(self, name: str) -> bool:
        # 若停留在搜索模式先退出；右侧标题确认不通过则放弃，绝不向错误对象发消息。
        cancel = self.page.get_by_text("取消", exact=True).first
        try:
            if await cancel.count() and await cancel.is_visible():
                await bionic.click_locator(self.page, cancel)
        except Exception:
            pass

        rows = None
        for selector in ('[data-e2e="conversation-item"]', '[class*="conversationConversationItem"]'):
            rows = self.page.locator(selector)
            for _ in range(6):
                try:
                    if await rows.count():
                        break
                except Exception:
                    pass
                await self.page.wait_for_timeout(1_000)
            if await rows.count():
                break

        outcome = await self._scan_conversation_rows(name, rows)
        if outcome != "none":
            return outcome == "found"

        # 首屏没找到：滚动加载更多会话（虚拟列表只渲染屏内行），逐屏扫描。
        # 滚动步长与停顿随机化，避免固定节奏的机械滚动特征。
        for _ in range(40):
            moved = await self.page.evaluate(_SCROLL_CONVERSATION_JS, random.randint(420, 720))
            if not isinstance(moved, dict) or not moved.get("ok"):
                break
            await self.page.wait_for_timeout(random.randint(700, 1300))
            outcome = await self._scan_conversation_rows(name, rows)
            if outcome != "none":
                return outcome == "found"
        return False

    async def _scan_conversation_rows(self, name: str, rows: Locator) -> str:
        # 返回 found（已打开并确认）/ abort（点到了但确认失败，停止）/ none（本屏无此人）
        try:
            count = await rows.count()
        except Exception:
            return "none"
        for index in range(count):
            row = rows.nth(index)
            try:
                if not await row.is_visible():
                    continue
                title = row.locator(
                    '[class*="conversationConversationItemtitle"], [class*="ConversationItemTitle"], '
                    '[class*="ConversationItemtitle"], [class*="conversation-item-title"]'
                ).first
                if not await title.count():
                    continue
                if not _name_matches((await title.text_content()) or "", name):
                    continue
                await bionic.click_locator(self.page, row, force=True)
                try:
                    await self._confirm_opened(name, timeout_ms=12_000)
                    return "found"
                except PageOperationError:
                    return "abort"
            except Exception:
                continue
        return "none"

    async def _search_and_click(self, name: str) -> None:
        search = await first_visible(self.page, SEARCH_INPUTS, self.timeout_ms)
        await bionic.click_locator(self.page, search)
        attempts = [name]
        variant = _normalize_name(name)
        if variant and variant != name.strip():
            attempts.append(variant)
        result = None
        query = name
        for query in attempts:
            await search.fill("")
            await search.fill(query)
            try:
                await search.press("Enter")
            except Exception:
                pass
            await self.page.wait_for_timeout(2_500)
            result = await self._search_result(name)
            if result is not None:
                break
        if result is None:
            try:
                count = await self.page.locator(
                    '[class*="SearchPanelitembox"], [class*="SearchPanelitem-box"], [class*="SearchPanelitem_box"]'
                ).count()
            except Exception:
                count = 0
            raise PageOperationError(
                f"搜索不到目标好友（搜索词「{query}」，结果 {count} 条；"
                "请确认昵称与抖音完全一致、双方互相关注或已有私信会话）"
            )
        await bionic.click_locator(self.page, result, force=True)

    async def _search_result(self, name: str) -> Locator | None:
        # Search mode renders a separate SearchPanel. Its "发消息" action is the
        # correct control; clicking the hidden conversation cache does not mount
        # the composer.
        #
        # Identity must be resolved from the per-result name node, never from the
        # collection container: `[class*="SearchPanelitem"]` also matches an outer
        # `SearchPanelitems` wrapper, whose descendants would then contain the
        # target name while `.first` returns another row's button. Scope to result
        # rows and require the matched name node and its button to be visible here.
        search_items = self.page.locator('[class*="SearchPanelitembox"], [class*="SearchPanelitem-box"], [class*="SearchPanelitem_box"]')
        name_selectors = (
            '[class*="SearchPanelitemtitle"]',
            '[class*="SearchPanelitemTitle"]',
            '[class*="SearchPanelitem_title"]',
            '[class*="SearchPanelitem-title"]',
            '[class*="SearchPanelitemname"]',
            '[class*="SearchPanelitemName"]',
            '[class*="SearchPanelitem_name"]',
            '[class*="SearchPanelitem-name"]',
        )

        # Two-phase priority: an exact friend name always wins over a group whose
        # display name happens to start with it. Pass 1 scans every search row for
        # an exact name; only if none is found does pass 2 accept a group member
        # count suffix like "4161(7)" for target "4161". This ordering guarantees
        # "test" never returns "test(7)" or "test1".
        for index in range(await search_items.count()):
            item = search_items.nth(index)
            name_locator = await _visible_exact_text_locator(item, name_selectors, name)
            if name_locator is None:
                continue
            button = item.locator('[class*="SearchPanelitemchat_btn"]').first
            try:
                if await button.count() and await button.is_visible():
                    return button
            except Exception:
                continue

        for index in range(await search_items.count()):
            item = search_items.nth(index)
            name_locator = await _visible_group_text_locator(item, name_selectors, name)
            if name_locator is None:
                continue
            button = item.locator('[class*="SearchPanelitemchat_btn"]').first
            try:
                if await button.count() and await button.is_visible():
                    return button
            except Exception:
                continue

        # 第三阶段：归一化匹配（忽略结尾标点 / emoji / 空格差异）。
        for index in range(await search_items.count()):
            item = search_items.nth(index)
            name_locator = await _visible_normalized_text_locator(item, name_selectors, name)
            if name_locator is None:
                continue
            button = item.locator('[class*="SearchPanelitemchat_btn"]').first
            try:
                if await button.count() and await button.is_visible():
                    return button
            except Exception:
                continue

        # The nickname node can be hidden while its conversation row is visible.
        # Locate and click the complete row instead of relying on text visibility.
        row_selectors = (
            '[data-e2e="conversation-item"]',
            '[class*="conversationConversationItem"]',
            '[class*="conversation-item"]',
            '[class*="ConversationItem"]',
        )
        title_selectors = (
            '[class*="conversationConversationItemtitle"]',
            '[class*="ConversationItemtitle"]',
            '[class*="ConversationItemTitle"]',
            '[class*="conversation-item-title"]',
            '[class*="conversation-item-Title"]',
        )
        for selector in row_selectors:
            rows = self.page.locator(selector)
            for index in range(await rows.count()):
                row = rows.nth(index)
                title_locator = await _visible_exact_text_locator(row, title_selectors, name)
                if title_locator is None:
                    continue
                try:
                    if await row.is_visible():
                        return row
                except Exception:
                    continue

        # Second-phase group suffix over conversation rows (same priority rule).
        for selector in row_selectors:
            rows = self.page.locator(selector)
            for index in range(await rows.count()):
                row = rows.nth(index)
                title_locator = await _visible_group_text_locator(row, title_selectors, name)
                if title_locator is None:
                    continue
                try:
                    if await row.is_visible():
                        return row
                except Exception:
                    continue

        # 归一化后仍可能命中会话行（名字带标点 / emoji 的行）。
        for selector in row_selectors:
            rows = self.page.locator(selector)
            for index in range(await rows.count()):
                row = rows.nth(index)
                title_locator = await _visible_normalized_text_locator(row, title_selectors, name)
                if title_locator is None:
                    continue
                try:
                    if await row.is_visible():
                        return row
                except Exception:
                    continue

        # Some Douyin builds render the title itself as hidden, but keep a visible
        # ancestor as the actionable result. Find that ancestor from the hidden title.
        # This hidden-title fallback stays STRICT exact only: a hidden stale name
        # node (group or plain) must never be trusted to resolve the recipient.
        hidden_titles = self.page.locator('[class*="conversationConversationItemtitle"]')
        for index in range(await hidden_titles.count()):
            title = hidden_titles.nth(index)
            if not await _text_equals(title, name):
                continue
            row = title.locator(
                "xpath=ancestor::*[contains(@class, 'conversationConversationItem')][1]"
            )
            if await row.count() and await row.is_visible():
                return row

        return None

    async def message_input(self) -> Locator:
        return await first_visible(self.page, MESSAGE_INPUTS, self.timeout_ms)

    async def _confirm_opened(self, name: str, timeout_ms: int | None = None) -> None:
        timeout = timeout_ms if timeout_ms is not None else self.confirm_timeout_ms
        deadline = asyncio.get_running_loop().time() + timeout / 1000
        while True:
            last_error = await self._chat_open_error(name)
            if last_error is None:
                return
            if asyncio.get_running_loop().time() >= deadline:
                raise last_error
            await self.page.wait_for_timeout(500)

    async def _chat_open_error(self, name: str) -> PageOperationError | None:
        # Confirm the right-side current chat by the authoritative chat title, which
        # must itself be visible. A visible header retaining a hidden stale name node
        # (common during SPA transitions) must not confirm the wrong recipient, and
        # a secondary username/title field must never substitute for the chat title.
        title_selectors = (
            '[class*="RightPanelHeadertitle"]',
            '[class*="RightPanelHeaderTitle"]',
            '[class*="RightPanelHeader_title"]',
            '[class*="RightPanelHeader-title"]',
            '[class*="chatHeadertitle"]',
            '[class*="ChatHeaderTitle"]',
            '[class*="chatHeader_title"]',
            '[class*="ChatHeader-title"]',
            '[class*="name"]',
            '[class*="Name"]',
            '[class*="nickname"]',
            '[class*="Nickname"]',
        )
        for selector in CHAT_PANEL_MARKERS[:3]:
            headers = self.page.locator(selector)
            for index in range(await headers.count()):
                header = headers.nth(index)
                try:
                    if not await header.is_visible():
                        continue
                except Exception:
                    continue
                if (
                    await _visible_exact_or_group_text_in(header, title_selectors, name)
                    or await _visible_normalized_text_locator(header, title_selectors, name) is not None
                ):
                    return None

        composer_visible = await self._composer_visible()
        return PageOperationError(
            f"点击搜索结果后无法确认聊天已打开（输入框: {'有' if composer_visible else '无'}）"
        )

    async def _composer_visible(self) -> bool:
        for selector in MESSAGE_INPUTS:
            locator = self.page.locator(selector).first
            try:
                if await locator.count() and await locator.is_visible():
                    return True
            except Exception:
                continue
        return False


async def _visible_exact_text_in(container: Locator, selectors: tuple[str, ...], expected: str) -> bool:
    return await _visible_exact_text_locator(container, selectors, expected) is not None


async def _visible_exact_text_locator(
    container: Locator, selectors: tuple[str, ...], expected: str
) -> Locator | None:
    for selector in selectors:
        nodes = container.locator(selector)
        for index in range(await nodes.count()):
            node = nodes.nth(index)
            if await _text_equals(node, expected):
                try:
                    if await node.is_visible():
                        return node
                except Exception:
                    continue
    return None


async def _visible_group_text_locator(
    container: Locator, selectors: tuple[str, ...], expected: str
) -> Locator | None:
    # Second-phase match for group chats: accepts a trailing "(N)"/"（N）"
    # member count. Only reached after the exact pass found nothing, so a bare
    # "test" never reaches here when an exact "test" row exists.
    for selector in selectors:
        nodes = container.locator(selector)
        for index in range(await nodes.count()):
            node = nodes.nth(index)
            if await _group_name_matches(node, expected):
                try:
                    if await node.is_visible():
                        return node
                except Exception:
                    continue
    return None


async def _visible_exact_or_group_text_in(
    container: Locator, selectors: tuple[str, ...], expected: str
) -> bool:
    # Chat-header confirmation: an exact title wins; otherwise a group member
    # count suffix also confirms. The node must be visible in both cases, so a
    # hidden stale title node can never confirm the wrong recipient.
    if await _visible_exact_text_locator(container, selectors, expected) is not None:
        return True
    return await _visible_group_text_locator(container, selectors, expected) is not None


async def _has_exact_text_in(container: Locator, selectors: tuple[str, ...], expected: str) -> bool:
    for selector in selectors:
        if await _has_exact_text(container.locator(selector), expected):
            return True
    return False


async def _has_exact_text(locators: Locator, expected: str) -> bool:
    for index in range(await locators.count()):
        if await _text_equals(locators.nth(index), expected):
            return True
    return False


async def _text_equals(locator: Locator, expected: str) -> bool:
    try:
        return (await locator.inner_text(timeout=500)).strip() == expected
    except Exception:
        return False


def _normalize_name(text: str) -> str:
    # 昵称比对忽略不可见差异：结尾标点（如「.」）、空格、emoji 等符号不参与比较，
    # 避免「A T L.🐯」这类名字因标点 / emoji 渲染差异导致搜不到或确认失败。
    t = unicodedata.normalize("NFKC", text or "")
    t = "".join(
        ch for ch in t
        if not ch.isspace() and unicodedata.category(ch)[0] not in ("S", "P")
    )
    return t.casefold()


def _name_matches(actual: str, expected: str) -> bool:
    actual = (actual or "").strip()
    expected = (expected or "").strip()
    if actual == expected:
        return True
    key = _normalize_name(expected)
    return bool(key) and _normalize_name(actual) == key


async def _name_matches_locator(locator: Locator, expected: str) -> bool:
    try:
        return _name_matches(await locator.inner_text(timeout=500), expected)
    except Exception:
        return False


async def _visible_normalized_text_locator(
    container: Locator, selectors: tuple[str, ...], expected: str
) -> Locator | None:
    for selector in selectors:
        nodes = container.locator(selector)
        for index in range(await nodes.count()):
            node = nodes.nth(index)
            if await _name_matches_locator(node, expected):
                try:
                    if await node.is_visible():
                        return node
                except Exception:
                    continue
    return None


# Matches a group chat display name: the configured target name optionally
# followed by exactly one pair of brackets containing a pure member count,
# e.g. "4161" / "4161(7)" / "4161（123）". This is an INDEPENDENT helper kept
# separate from _text_equals so the friend exact-match semantics stay strict:
# it must never let "test" match "test1" (no trailing brackets to legitimize a
# longer name). re.fullmatch anchors both ends; re.escape makes the name literal.
_GROUP_COUNT_SUFFIX_RE_TEMPLATE = r"{name}\s*[\(（]\s*\d+\s*[\)）]"


def _group_count_suffix_matches(actual: str, expected: str) -> bool:
    actual = actual.strip()
    expected = expected.strip()
    if actual == expected:
        return True
    pattern = _GROUP_COUNT_SUFFIX_RE_TEMPLATE.format(name=re.escape(expected))
    return re.fullmatch(pattern, actual) is not None


async def _group_name_matches(locator: Locator, expected: str) -> bool:
    try:
        return _group_count_suffix_matches(
            await locator.inner_text(timeout=500), expected
        )
    except Exception:
        return False


async def first_visible(page: Page, selectors: tuple[str, ...], timeout_ms: int = 15_000) -> Locator:
    per_selector = max(500, timeout_ms // max(1, len(selectors)))
    for selector in selectors:
        locator = page.locator(selector).first
        try:
            await locator.wait_for(state="visible", timeout=per_selector)
            return locator
        except Exception:
            continue
    raise PageOperationError(f"找不到页面元素，已尝试: {', '.join(selectors)}")
