"""ElevenLabs streaming speech synthesis (multi-context WebSocket).

The connection stays open and is reused; each reply opens a new context, so there is no handshake per reply.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import urlencode

from websockets.exceptions import ConnectionClosed

from ..errors import ServiceError, kind_from_text
from . import _ws
from .base import TTSProvider, require_key

INACTIVITY_S = 180       # how long an idle connection stays open on the server (the maximum the API allows)
FIRST_AUDIO_WAIT_S = 5   # closing a context before the first audio may produce no sound, so wait for audio to start
REPLY_TIMEOUT_S = 10     # no audio this long after sending text means the connection is broken


def _field(data: dict, *names: str):
    for n in names:
        if n in data:
            return data[n]
    return None


class ElevenLabsTTS(TTSProvider):
    """ElevenLabs streaming speech synthesis.

    api_key defaults to ELEVENLABS_API_KEY; voice_id defaults to ELEVENLABS_VOICE_ID.
    language: e.g. "en" or "zh"; None = detect automatically.
    voice_settings: e.g. {"speed": 1.1, "stability": 0.5}.
    """
    URL = "wss://api.elevenlabs.io/v1/text-to-speech"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        voice_id: str | None = None,
        model: str = "eleven_flash_v2_5",
        language: str | None = None,
        voice_settings: dict[str, Any] | None = None,
    ):
        self._api_key, self._voice_id = api_key, voice_id   # checked on first use
        self.model = model
        self.language = language
        self.voice_settings = voice_settings or {}
        self._ws = None
        self._last_used = 0.0
        self._lock = asyncio.Lock()

    @property
    def api_key(self) -> str:
        return require_key(self._api_key, "ELEVENLABS_API_KEY", "ElevenLabs")

    @property
    def voice_id(self) -> str:
        return require_key(self._voice_id, "ELEVENLABS_VOICE_ID", "ElevenLabs voice_id")

    def validate(self) -> None:
        _ = self.api_key, self.voice_id   # raise if missing

    def _url(self) -> str:
        params = {
            "model_id": self.model,
            "output_format": f"pcm_{self.sample_rate}",
            "inactivity_timeout": str(INACTIVITY_S),
        }
        if self.language:
            params["language_code"] = self.language
        return (
            f"{self.URL}/{self.voice_id}/multi-stream-input?"
            + urlencode(params)
        )

    # --- connection ---------------------------------------------------------
    async def _connection(self, fresh: bool = False):
        stale = time.perf_counter() - self._last_used > INACTIVITY_S - 10
        if fresh or stale or not _ws.is_open(self._ws):
            _ws.discard(self._ws)
            self._ws = await _ws.connect(self._url(), {"xi-api-key": self.api_key})
        self._last_used = time.perf_counter()
        return self._ws

    async def warmup(self) -> None:
        async with self._lock:
            await self._connection()

    async def close(self) -> None:
        if _ws.is_open(self._ws):
            with contextlib.suppress(Exception):
                await self._ws.send(json.dumps({"close_socket": True}))
        _ws.discard(self._ws)
        self._ws = None

    # --- one reply ----------------------------------------------------------
    async def stream(self, text: AsyncIterator[str]) -> AsyncIterator[bytes]:
        async with self._lock:
            sent: list[str] = []     # text already sent, resent if the connection drops at the wrong moment
            pending = asyncio.Queue()
            text_done = asyncio.Event()

            async def read_text() -> None:
                async for piece in text:
                    pending.put_nowait(piece)
                text_done.set()

            reader = asyncio.create_task(read_text())
            try:
                for attempt in range(2):
                    got_audio = False
                    try:
                        async for pcm in self._run_context(sent, pending, text_done):
                            got_audio = True
                            yield pcm
                        return
                    except ConnectionClosed:
                        self._ws = None
                        if got_audio or attempt:   # audio already played, so it cannot be redone
                            raise
            finally:
                reader.cancel()

    async def _run_context(self, sent: list[str], pending: asyncio.Queue, text_done: asyncio.Event):
        ws = await self._connection()
        ctx = uuid.uuid4().hex
        init: dict[str, Any] = {"text": " ", "context_id": ctx}
        if self.voice_settings:
            init["voice_settings"] = self.voice_settings
        await ws.send(json.dumps(init))
        first_audio = asyncio.Event()
        # When text was last sent, and when audio last arrived. Audio is owed only for text sent after the last audio,
        # so a long pause between sentences (a slow command or MCP call) is not mistaken for a broken connection.
        clock = {"sent": 0.0, "audio": 0.0}

        async def send() -> None:
            for piece in sent:   # resend after reconnecting
                await ws.send(json.dumps({"text": piece + " ", "context_id": ctx, "flush": True}))
                clock["sent"] = time.perf_counter()
            while not (text_done.is_set() and pending.empty()):
                get = asyncio.ensure_future(pending.get())
                done_wait = asyncio.ensure_future(text_done.wait())
                await asyncio.wait({get, done_wait}, return_when=asyncio.FIRST_COMPLETED)
                done_wait.cancel()
                if not get.done():
                    get.cancel()
                    continue
                piece = get.result()
                sent.append(piece)
                # The chunker already split sentences; flush so it is synthesized right away
                await ws.send(json.dumps({"text": piece + " ", "context_id": ctx, "flush": True}))
                clock["sent"] = time.perf_counter()
            if sent:
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(first_audio.wait(), FIRST_AUDIO_WAIT_S)
            # Close the context: remaining audio is sent, ending with is_final
            await ws.send(json.dumps({"context_id": ctx, "close_context": True}))
            clock["sent"] = time.perf_counter()   # the final message is owed now

        sender = asyncio.create_task(send())
        finished = False
        try:
            while True:
                if sender.done() and sender.exception():
                    raise sender.exception()
                raw = await _ws.recv(ws, 0.1)
                if raw is None:
                    owed = clock["sent"] > clock["audio"]
                    if owed and time.perf_counter() - max(clock["sent"], clock["audio"]) > REPLY_TIMEOUT_S:
                        raise TimeoutError("speech synthesis did not respond")
                    continue
                data = json.loads(raw)
                if data.get("error") or data.get("message_type") == "error":
                    text = str(data.get("error") or data.get("message") or "")
                    raise ServiceError(kind_from_text(text) or "service", "tts", text[:200])
                if _field(data, "context_id", "contextId") not in (ctx, None):
                    continue   # a late message from an interrupted reply
                if data.get("audio"):
                    clock["audio"] = time.perf_counter()
                    first_audio.set()
                    yield base64.b64decode(data["audio"])
                if _field(data, "is_final", "isFinal"):
                    finished = True
                    break
        finally:
            sender.cancel()
            self._last_used = time.perf_counter()
            if not finished and _ws.is_open(ws):   # interrupted: close this context and keep the connection
                with contextlib.suppress(Exception):
                    await asyncio.shield(ws.send(json.dumps({"context_id": ctx, "close_context": True})))
