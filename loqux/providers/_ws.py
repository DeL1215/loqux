"""Shared WebSocket helpers."""
from __future__ import annotations

import asyncio
import contextlib

from websockets.asyncio.client import connect as _connect
from websockets.exceptions import InvalidStatus
from websockets.protocol import State

PING_S = 5            # ping every 5 seconds, so a dropped connection is noticed within about 10 seconds
CONNECT_TIMEOUT_S = 10
RETRY_DELAYS_S = (0.5, 1.5)

_closing: set[asyncio.Task] = set()


def is_open(ws) -> bool:
    return ws is not None and ws.state is State.OPEN


async def connect(url: str, headers: dict):
    """Open a connection; network errors are retried a few times, key errors (HTTP 401 etc.) are not."""
    for delay in (*RETRY_DELAYS_S, None):
        try:
            return await _connect(url, additional_headers=headers, open_timeout=CONNECT_TIMEOUT_S,
                                  ping_interval=PING_S, ping_timeout=PING_S)
        except InvalidStatus:
            raise
        except (TimeoutError, OSError):
            if delay is None:
                raise
            await asyncio.sleep(delay)


def discard(ws) -> None:
    """Close a connection in the background (safe to call while being cancelled)."""
    if ws is None:
        return

    async def _close() -> None:
        with contextlib.suppress(Exception):
            await ws.close()

    t = asyncio.ensure_future(_close())
    _closing.add(t)
    t.add_done_callback(_closing.discard)


async def recv(ws, timeout: float):
    """Receive one message; returns None on timeout. Cancelling websockets recv does not lose data."""
    try:
        return await asyncio.wait_for(ws.recv(), timeout)
    except TimeoutError:
        return None
