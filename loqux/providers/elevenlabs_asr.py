"""ElevenLabs realtime speech recognition (Scribe v3 Live, WebSocket).

Shares ELEVENLABS_API_KEY with ElevenLabsTTS.
Uses turn prediction by default: the model judges from context whether the user has finished, reported as Transcript.end_of_turn.
The connection stays open and is reused; after an interrupt or disconnect, the next utterance reconnects automatically.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Literal
from urllib.parse import urlencode

from websockets.exceptions import ConnectionClosed

from ..config import ConfigError
from ..errors import ServiceError
from ..types import Transcript
from . import _ws
from .base import ASRProvider, require_key

log = logging.getLogger(__name__)

SEND_EVERY_MS = 100      # send audio every 100 ms
COMMIT_WAIT_S = 1.5      # how long to wait for the result after requesting a commit
COMMIT_GRACE_S = 0.4     # after the audio ends, how long to let the service commit on its own before we do


class ElevenLabsASR(ASRProvider):
    """ElevenLabs realtime speech recognition.

    api_key defaults to ELEVENLABS_API_KEY.
    language: a language hint such as "en" or "zh"; None = detect automatically.
    secondary_languages: other languages that may be mixed in, e.g. language="zh", secondary_languages=["en"] for Chinese mixed with English.
    keyterms: hints for names and terms (e.g. the robot's name).
    commit_strategy: "turn_prediction" (judges from meaning) or "vad" (silence only).
    opencc: converts the script of the transcript. Default "auto": when language is Chinese (zh, zho, cmn), converts to
        Traditional Chinese with Taiwan vocabulary ("s2twp"), since ElevenLabs returns Simplified Chinese. Use another OpenCC config, or None to disable.
    """
    URL = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "scribe_v3_live",
        language: str | None = None,
        secondary_languages: list[str] = (),
        keyterms: list[str] = (),
        commit_strategy: Literal["turn_prediction", "vad"] = "turn_prediction",
        opencc: str | None = "auto",
    ):
        self._api_key = api_key   # checked on first use, so text-only testing does not need it
        self.model = model
        self.language = language
        self.secondary_languages = list(secondary_languages)
        self.keyterms = list(keyterms)
        self.commit_strategy = commit_strategy
        self.opencc = _resolve_opencc(opencc, language)
        self._converter = None
        self._ws = None
        self._lock = asyncio.Lock()

    @property
    def api_key(self) -> str:
        return require_key(self._api_key, "ELEVENLABS_API_KEY", "ElevenLabs")

    def validate(self) -> None:
        _ = self.api_key          # raises if the key is missing
        self._convert("")

    def _convert(self, text: str) -> str:
        if self._converter is None:
            self._converter = _make_converter(self.opencc)
        return self._converter(text)

    def _url(self) -> str:
        params = [
            ("model_id", self.model),
            ("audio_format", f"pcm_{self.sample_rate}"),
            ("commit_strategy", self.commit_strategy),
        ]
        if self.language:
            params.append(("language_code", self.language))
        params += [("secondary_languages", lang) for lang in self.secondary_languages]
        params += [("keyterms", k) for k in self.keyterms]
        return f"{self.URL}?{urlencode(params)}"

    # --- connection ---------------------------------------------------------
    async def _connection(self):
        if not _ws.is_open(self._ws):
            _ws.discard(self._ws)
            self._ws = await _ws.connect(self._url(), {"xi-api-key": self.api_key})
        return self._ws

    def _drop(self) -> None:
        _ws.discard(self._ws)
        self._ws = None

    async def warmup(self) -> None:
        async with self._lock:
            await self._connection()

    async def close(self) -> None:
        self._drop()

    # --- one utterance ------------------------------------------------------
    def _parse(self, raw) -> Transcript | None:
        data = json.loads(raw)
        kind = data.get("message_type")
        if kind == "commit_throttled":   # a commit came too soon after the service's own; it closes the session
            log.debug("ASR commit throttled; reconnecting next time")
            return None
        if data.get("error") or kind in ("error", "invalid_request"):
            code = str(data.get("error") or kind)
            raise ServiceError(_ERROR_KINDS.get(code, "service"), "asr", code)
        text = self._convert(data.get("text") or "")
        if kind == "partial_transcript":
            return Transcript(text, False) if text else None
        if kind == "committed_transcript":   # turn prediction or VAD decided this segment is finished
            return Transcript(text, True, end_of_turn=True)
        return None   # session_started, final_transcript, etc.

    async def stream(self, audio: AsyncIterator[bytes]) -> AsyncIterator[Transcript]:
        async with self._lock:
            ws = await self._connection()
            try:
                while (raw := await _ws.recv(ws, 0.01)) is not None:   # drop late messages from the previous utterance
                    self._parse(raw)                                     # but still raise errors they carry
            except ConnectionClosed:   # the service closed the session since the last utterance: start a new one
                self._drop()
                ws = await self._connection()
            # pending: interim results received but not committed; committed: this segment is already committed
            state = {"pending": False, "committed": False, "commit_sent": False}
            ended = asyncio.Event()

            async def send() -> None:
                batch, limit = bytearray(), self.sample_rate * 2 * SEND_EVERY_MS // 1000
                sent_any = False
                async for chunk in audio:
                    batch += chunk
                    if len(batch) >= limit:
                        await ws.send(_chunk(bytes(batch), self.sample_rate))
                        batch.clear()
                        sent_any = True
                if batch:
                    await ws.send(_chunk(bytes(batch), self.sample_rate))
                    sent_any = True
                def needs_commit() -> bool:
                    return state["pending"] or not state["committed"]

                if sent_any and needs_commit():
                    # Give the service's own turn prediction a moment to commit first. A manual commit
                    # right after one is throttled, and the service then closes the session.
                    # Silence keeps the stream going meanwhile.
                    grace_end = time.perf_counter() + COMMIT_GRACE_S
                    while needs_commit() and time.perf_counter() < grace_end:
                        await ws.send(_chunk(SILENCE * 5, self.sample_rate))
                        await asyncio.sleep(0.1)
                    if needs_commit():
                        # The commit flag rides on an audio chunk; a standalone "commit" message is rejected.
                        state["commit_sent"] = True
                        state["committed"] = False
                        await ws.send(_chunk(SILENCE, self.sample_rate, commit=True))
                ended.set()

            sender = asyncio.create_task(send())
            ok = False
            try:
                deadline = None
                while True:
                    if sender.done() and sender.exception():
                        raise sender.exception()
                    if ended.is_set():
                        if not state["commit_sent"] or state["committed"]:
                            break
                        deadline = deadline or time.perf_counter() + COMMIT_WAIT_S
                        if time.perf_counter() > deadline:
                            break
                    raw = await _ws.recv(ws, 0.05)
                    if raw is None:
                        continue
                    t = self._parse(raw)
                    if t is None:
                        continue
                    if t.is_final:
                        state["pending"], state["committed"] = False, True
                    else:
                        state["pending"] = True
                    yield t
                ok = True
            finally:
                sender.cancel()
                if not ok:   # cancelled or failed midway: the connection state is unknown, so reconnect next time
                    self._drop()


_ERROR_KINDS = {
    "auth_error": "auth", "unaccepted_terms": "auth",
    "quota_exceeded": "quota",
    "rate_limited": "rate_limit", "resource_exhausted": "rate_limit", "queue_overflow": "rate_limit",
}


SILENCE = bytes(640)   # 20 ms of silence at 16 kHz, carries a commit when no audio is left


def _chunk(pcm: bytes, sample_rate: int, commit: bool = False) -> str:
    return json.dumps({
        "message_type": "input_audio_chunk",
        "audio_base_64": base64.b64encode(pcm).decode(),
        "commit": commit,
        "sample_rate": sample_rate,
    })


CHINESE = {"zh", "zho", "chi", "cmn"}


def _resolve_opencc(opencc: str | None, language: str | None) -> str | None:
    if opencc != "auto":
        return opencc
    base = (language or "").lower().replace("_", "-").split("-")[0]
    return "s2twp" if base in CHINESE else None


def _make_converter(config: str | None):
    if not config:
        return lambda s: s
    try:
        from opencc import OpenCC
    except ImportError as e:
        raise ConfigError("opencc not found; reinstall loqux: pip install opencc-python-reimplemented") from e
    try:
        cc = OpenCC(config)
    except Exception:
        cc = OpenCC(f"{config}.json")   # how the official OpenCC package names configs
    return cc.convert
