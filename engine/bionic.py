"""物理级仿生防风控：指尖微调、分段阻尼轨迹与拟人打字节奏。

点击一律派发合成指针序列（pointerover → move 轨迹 → down → up → click）：
抖音页面在 window 捕获层会吞掉受信任鼠标事件（2026-12 实测），
合成事件能直接触达 React 处理器，同时轨迹与微抖还原真人手感。
"""
from __future__ import annotations

import asyncio
import random

_ENABLED = True


def set_enabled(value: bool) -> None:
    global _ENABLED
    _ENABLED = bool(value)


def is_enabled() -> bool:
    return _ENABLED


def _jitter(radius: float) -> float:
    return random.uniform(-radius, radius)


_BIONIC_CLICK_JS = """async ([x, y]) => {
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const clampX = (v) => Math.max(1, Math.min(window.innerWidth - 2, v));
  const clampY = (v) => Math.max(1, Math.min(window.innerHeight - 2, v));
  const target = document.elementFromPoint(x, y);
  if (!target) return false;
  const base = (cx, cy) => ({bubbles: true, cancelable: true, composed: true, view: window, button: 0, clientX: cx, clientY: cy});
  const ptr = {pointerId: 1, pointerType: 'mouse', isPrimary: true};
  const elAt = (cx, cy) => document.elementFromPoint(cx, cy) || target;

  // 分段阻尼轨迹：从随机方向的接近点滑向目标，末段减速，每步带微抖。
  const angle = Math.random() * Math.PI * 2;
  const dist = 18 + Math.random() * 30;
  const sx = clampX(x + Math.cos(angle) * dist);
  const sy = clampY(y + Math.sin(angle) * dist);
  const steps = 5 + Math.floor(Math.random() * 5);
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const ease = 1 - Math.pow(1 - t, 3);
    const jx = i === steps ? x : clampX(sx + (x - sx) * ease + (Math.random() - 0.5) * 1.6);
    const jy = i === steps ? y : clampY(sy + (y - sy) * ease + (Math.random() - 0.5) * 1.6);
    const hover = elAt(jx, jy);
    hover.dispatchEvent(new PointerEvent('pointermove', {...base(jx, jy), ...ptr, buttons: 0}));
    hover.dispatchEvent(new MouseEvent('mousemove', {...base(jx, jy), buttons: 0}));
    await sleep(8 + Math.random() * 22);
  }
  // 悬停稳定后做一次亚像素微调（手指落点前的最后校准）。
  const settle = elAt(x, y);
  settle.dispatchEvent(new PointerEvent('pointermove', {...base(clampX(x + (Math.random() - 0.5) * 1.2), clampY(y + (Math.random() - 0.5) * 1.2)), ...ptr, buttons: 0}));
  await sleep(30 + Math.random() * 120);

  const el = elAt(x, y);
  try { el.focus(); } catch (e) {}
  el.dispatchEvent(new PointerEvent('pointerover', {...base(x, y), ...ptr, buttons: 0}));
  el.dispatchEvent(new PointerEvent('pointerenter', {...base(x, y), ...ptr, buttons: 0}));
  el.dispatchEvent(new PointerEvent('pointerdown', {...base(x, y), ...ptr, buttons: 1}));
  el.dispatchEvent(new MouseEvent('mousedown', {...base(x, y), buttons: 1, detail: 1}));
  await sleep(40 + Math.random() * 90);
  el.dispatchEvent(new PointerEvent('pointerup', {...base(x, y), ...ptr, buttons: 0}));
  el.dispatchEvent(new MouseEvent('mouseup', {...base(x, y), buttons: 0, detail: 1}));
  el.dispatchEvent(new MouseEvent('click', {...base(x, y), buttons: 0, detail: 1}));
  // 合成事件不触发默认聚焦：输入框手动聚焦，保证后续打字有落点。
  try {
    const label = el.closest('label');
    const editable = el.closest('input,textarea,select,[contenteditable=""],[contenteditable="true"]')
      || (label && label.control)
      || (el.querySelector ? el.querySelector('input,textarea,[contenteditable=""],[contenteditable="true"]') : null);
    if (editable) editable.focus();
  } catch (e) {}
  return true;
}"""


async def click_point(page, x: float, y: float) -> bool:
    """在 (x, y) 附近带指尖微调地点击；返回是否派发成功。"""
    tx = x + _jitter(2.5) if _ENABLED else x
    ty = y + _jitter(2.5) if _ENABLED else y
    try:
        if await page.evaluate(_BIONIC_CLICK_JS, [float(tx), float(ty)]):
            return True
    except Exception:
        pass
    try:
        await page.mouse.click(x, y)
        return True
    except Exception:
        return False


async def click_locator(page, locator, force: bool = False) -> None:
    """优先在元素内随机取点做仿生点击；元素不可见时退回原生点击。"""
    if _ENABLED:
        try:
            await locator.scroll_into_view_if_needed(timeout=3_000)
        except Exception:
            pass
        try:
            box = await locator.bounding_box()
        except Exception:
            box = None
        if box and box.get("width", 0) > 0 and box.get("height", 0) > 0:
            x = box["x"] + box["width"] * random.uniform(0.2, 0.8)
            y = box["y"] + box["height"] * random.uniform(0.3, 0.85)
            if await click_point(page, x, y):
                return
    await locator.click(force=force)


async def type_text(page, text: str) -> None:
    """按人的节奏分段敲入文字（受控输入逐段触发 input 事件）。"""
    if not _ENABLED or len(text) < 2:
        await page.keyboard.insert_text(text)
        return
    index = 0
    while index < len(text):
        step = random.randint(2, 6)
        await page.keyboard.insert_text(text[index:index + step])
        index += step
        await asyncio.sleep(random.uniform(0.025, 0.09))


async def pause(page, low_ms: int = 150, high_ms: int = 450) -> None:
    """仿生微停顿。"""
    if not _ENABLED:
        return
    try:
        await page.wait_for_timeout(random.randint(low_ms, high_ms))
    except Exception:
        pass
