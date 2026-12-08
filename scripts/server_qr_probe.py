"""服务器侧二维码探针：跑真实登录流程 90 秒，抓到二维码即保存，用于验证云端出码链路。"""
from __future__ import annotations

import asyncio
from pathlib import Path

from engine.login import interactive_login

OUT = Path("/tmp/qr_live.png")
STATE = Path("/tmp/qr_probe_state.json")


def report(state: str, message: str) -> None:
    print(f"REPORT {state}: {message}", flush=True)


def on_qr(data: bytes) -> None:
    OUT.write_bytes(data)
    print(f"QR_BYTES {len(data)}", flush=True)


async def main() -> None:
    try:
        await asyncio.wait_for(
            interactive_login(STATE, report, on_qr=on_qr, headless=False),
            timeout=110,
        )
        print("RESULT logged_in_unexpected", flush=True)
    except asyncio.TimeoutError:
        print("RESULT qr_probe_done", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"RESULT error: {exc}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
