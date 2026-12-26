"""Error classification: turn errors from each SDK and WebSocket into a few kinds users can act on.

ServiceError.kind:
  auth        invalid API key, missing permission, or terms of service not accepted
  quota       quota or credit used up
  rate_limit  too many requests, or the service is busy
  network     cannot connect, disconnected, or timed out
  service     the service itself failed (5xx or other server errors)
  unknown     anything else
"""
from __future__ import annotations

import asyncio
import socket
from typing import Literal

Kind = Literal["auth", "quota", "rate_limit", "network", "service", "unknown"]
Component = Literal["asr", "llm", "tts"]

SERVICE_NAMES = {"asr": "Speech recognition", "llm": "LLM", "tts": "Speech synthesis"}

HINTS: dict[str, str] = {
    "auth": "the API key is invalid or lacks permission; run loqux setup --check",
    "quota": "quota or credit is used up; check your account on the provider's website",
    "rate_limit": "too many requests or the service is busy; try again later",
    "network": "cannot reach the service",
    "service": "the service had a temporary error; try again later",
    "unknown": "an error occurred",
}

# Errors that recover on their own; auth and quota need the user to act
RETRYABLE = {"rate_limit", "network", "service"}

_AUTH_WORDS = ("api key", "api_key", "apikey", "unauthorized", "auth", "permission", "forbidden",
               "unaccepted_terms", "invalid key")
_QUOTA_WORDS = ("quota", "credit", "balance", "billing", "insufficient", "payment", "exceeded your")
_RATE_WORDS = ("rate limit", "rate_limit", "too many", "overloaded", "resource_exhausted",
               "queue_overflow", "concurrency", "busy")


class ServiceError(Exception):
    """A classified error. The original exception is in __cause__."""

    def __init__(self, kind: Kind, component: Component | None, detail: str = ""):
        self.kind = kind
        self.component = component
        self.detail = detail
        name = SERVICE_NAMES.get(component or "", "")
        msg = f"{name}: {HINTS[kind]}" if name else HINTS[kind]
        super().__init__(f"{msg} ({detail})" if detail else msg)

    @property
    def retryable(self) -> bool:
        return self.kind in RETRYABLE


def kind_from_text(text: str) -> Kind | None:
    t = text.lower()
    if any(w in t for w in _QUOTA_WORDS):
        return "quota"
    if any(w in t for w in _AUTH_WORDS):
        return "auth"
    if any(w in t for w in _RATE_WORDS):
        return "rate_limit"
    return None


def kind_from_status(status: int) -> Kind:
    if status in (401, 403):
        return "auth"
    if status == 402:
        return "quota"
    if status == 429:
        return "rate_limit"
    if status >= 500:
        return "service"
    return "unknown"


def classify(e: BaseException, component: Component | None = None) -> ServiceError:
    """Turn any exception into a ServiceError. Already classified errors are returned as is."""
    if isinstance(e, ServiceError):
        if e.component is None and component:
            e.component = component
        return e
    from .config import ConfigError
    if isinstance(e, ConfigError):   # e.g. a missing API key
        err = ServiceError("auth", component, str(e))
        err.__cause__ = e
        return err
    kind, detail = _classify(e)
    err = ServiceError(kind, component, detail)
    err.__cause__ = e
    return err


def _classify(e: BaseException) -> tuple[Kind, str]:
    # Anthropic SDK
    try:
        import anthropic
    except ImportError:   # pragma: no cover
        anthropic = None
    if anthropic is not None and isinstance(e, anthropic.APIError):
        if isinstance(e, (anthropic.APIConnectionError, anthropic.APITimeoutError)):
            return "network", ""
        status = getattr(e, "status_code", None)
        text = str(getattr(e, "message", "") or e)
        if status is not None:
            if status == 400 and kind_from_text(text) == "quota":   # e.g. insufficient credit
                return "quota", text[:200]
            if status == 529:
                return "rate_limit", "overloaded"
            k = kind_from_status(status)
            return k, f"HTTP {status}" + (f" {text[:200]}" if k == "unknown" else "")
        return "unknown", text[:200]

    # WebSocket
    from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus
    if isinstance(e, InvalidStatus):
        status = e.response.status_code
        return kind_from_status(status), f"HTTP {status}"
    if isinstance(e, ConnectionClosed):
        rcvd = e.rcvd
        if rcvd is None:   # no close frame received: the network dropped
            return "network", "connection lost"
        reason = rcvd.reason or ""
        return kind_from_text(reason) or "service", f"connection closed {rcvd.code} {reason}".strip()
    if isinstance(e, InvalidHandshake):
        return "service", str(e)[:200]

    # Plain network errors
    if isinstance(e, (socket.gaierror, ConnectionError, TimeoutError, asyncio.TimeoutError)):
        return "network", type(e).__name__
    if isinstance(e, OSError) and e.errno is not None:
        return "network", str(e)[:200]

    return kind_from_text(str(e)) or "unknown", f"{type(e).__name__}: {e}"[:200]
