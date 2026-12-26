"""VoiceAgent: the main voice conversation flow.

Once the entrance is open: audio -> streaming ASR -> end-of-turn detection -> streaming LLM -> sentence chunking -> streaming TTS -> output.
When the entrance opens is up to you (a button, your own VAD, a wake word...). The core has no built-in trigger.
The agent does not listen while it is speaking (half-duplex), so it cannot be triggered by its own voice.
"""
from __future__ import annotations

import asyncio
import contextlib
import inspect
import json
import logging
import time
import weakref
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .audio import FRAME_MS, VAD
from .chunker import SentenceChunker, is_cjk, text_units
from .commands import CommandRegistry
from .config import (
    ChunkConfig,
    ConfigError,
    McpServer,
    OutputConfig,
    Settings,
    TurnConfig,
    deep_merge,
    load_env,
    read_yaml,
)
from .errors import ServiceError, classify
from .filters import BUILTIN_FILTERS
from .peripherals import NoCamera, Peripherals
from .prompt import build_system_prompt
from .providers import create_provider
from .providers.base import ASRProvider, LLMProvider, TTSProvider
from .turn import TurnDetector
from .types import Done, Image, McpCall, TextDelta, ToolCall, TurnMetrics

log = logging.getLogger(__name__)

SPEECH_START_MS = 100    # once open, how much speech before audio is sent to ASR (silence is not sent, which saves cost)
PREROLL_MS = 300         # audio kept from before open(), so a slightly late trigger does not cut off the first word
NETWORK_CHECK_S = 3.0    # how often to check whether the network is back after going offline
KEEP_PICTURES = 2        # pictures kept in the conversation; older ones are replaced by a short note
DEFAULT_SPEECH_RATE = 4.0   # initial speech rate estimate (text units per second), calibrated from real playback


async def _call(handlers: list[Callable], *args: Any) -> None:
    for h in handlers:
        try:
            r = h(*args)
            if inspect.isawaitable(r):
                await r
        except Exception:
            log.exception("Callback failed")


class VoiceAgent:
    """A voice conversation agent. Every setting can be passed as an argument, or loaded from YAML with from_config.

    asr / llm / tts accept a provider object (e.g. ElevenLabsASR(language="zh")),
    a name ("elevenlabs"), or a dict ({"provider": "elevenlabs", "language": "zh"}).
    Setting groups accept a settings object or a dict containing only the values you want to change.
    """

    def __init__(
        self,
        *,
        prompt: str = "",
        mode: str = "voice_only",
        asr: ASRProvider | str | dict = "elevenlabs",
        llm: LLMProvider | str | dict = "anthropic",
        tts: TTSProvider | str | dict = "elevenlabs",
        effort: str = "low",
        peripherals: Peripherals | None = None,
        mcp: list[McpServer | dict] = (),
        turn_detection: TurnConfig | dict | None = None,
        output: OutputConfig | dict | None = None,
        memory_turns: int = 20,
        max_tool_rounds: int = 8,
        turn_detector: TurnDetector | None = None,
        env_file: str | Path | None = ".env",
    ):
        load_env(env_file)
        groups = dict(turn_detection=turn_detection, output=output)
        try:
            self.config = Settings(
                prompt=prompt, mode=mode, effort=effort, memory_turns=memory_turns, max_tool_rounds=max_tool_rounds,
                **{k: v for k, v in groups.items() if v is not None},
            )
        except ValidationError as e:
            raise ConfigError(f"Invalid settings:\n{e}") from e

        # ASR and TTS are created on first use, so text-only testing does not need their API keys
        self._asr_spec, self._tts_spec = asr, tts
        self._asr: ASRProvider | None = None
        self._tts: TTSProvider | None = None
        self.llm: LLMProvider = create_provider("llm", llm)
        self.peripherals = peripherals
        self._camera_on = False
        try:
            self.mcp = [m if isinstance(m, McpServer) else McpServer(**m) for m in mcp]
        except ValidationError as e:
            raise ConfigError(f"Invalid MCP settings:\n{e}") from e

        self.commands = CommandRegistry()
        self.command = self.commands.command
        self.on_command = self.commands.on_command

        self.turn = turn_detector or TurnDetector(self.config.turn_detection)
        self.filters: list[Callable[[str], str]] = list(BUILTIN_FILTERS)

        self.history: list[Any] = []
        self._turn_starts: list[int] = []
        self._response: asyncio.Task | None = None
        self._text_handlers: list[Callable] = []
        self._transcript_handlers: list[Callable] = []
        self._error_handlers: list[Callable] = []
        self._metrics_handlers: list[Callable] = []
        self._mcp_handlers: list[Callable] = []
        self._picture_handlers: list[Callable] = []
        self._connection_handlers: list[Callable] = []
        self._refusal_handler: Callable[[str], Any] | None = None
        self.online = True                         # whether the network is reachable (detected automatically)
        self._open = False                         # whether the entrance is open
        self._keep_open = False
        self._close_request: str | None = None     # close() asked to end the current utterance: "submit" / "discard"
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event: asyncio.Event | None = None
        self._speech_rate = DEFAULT_SPEECH_RATE
        self._interrupted: weakref.WeakSet[asyncio.Task] = weakref.WeakSet()   # responses stopped by interrupt()
        self._running = False                     # True while run() or async with is active
        self._listener: asyncio.Task | None = None
        self._network_watch: asyncio.Task | None = None
        self._context_provider: Callable[[], Any] | None = None
        self._tasks: set[asyncio.Task] = set()     # fire-and-forget tasks, kept so they are not garbage collected

    @classmethod
    def from_config(cls, path: str | Path, *, env_file: str | Path | None = None, **overrides: Any) -> VoiceAgent:
        """Create an agent from YAML. YAML keys are the same as the constructor arguments; overrides win over YAML.

        A dict override of a nested setting only changes the given values, e.g. llm={"model": "claude-sonnet-5-5"}.
        By default, .env is read from the same folder as the config file.
        """
        load_env(env_file or Path(path).parent / ".env")   # load first, so ${VAR} in the YAML can be resolved
        data = deep_merge(read_yaml(path), overrides)
        try:
            return cls(**data, env_file=None)
        except TypeError as e:
            raise ConfigError(f"Unknown setting in config file: {e}") from e

    @property
    def asr(self) -> ASRProvider:
        if self._asr is None:
            self._asr = create_provider("asr", self._asr_spec)
        return self._asr

    @asr.setter
    def asr(self, value: ASRProvider) -> None:
        self._asr = value

    @property
    def tts(self) -> TTSProvider:
        if self._tts is None:
            self._tts = create_provider("tts", self._tts_spec)
        return self._tts

    @tts.setter
    def tts(self, value: TTSProvider) -> None:
        self._tts = value

    # --- callbacks ----------------------------------------------------------
    def on_text(self, f: Callable[[str], Any]) -> Callable:
        """Called with each piece of text the LLM produces (e.g. to show it on a screen)."""
        self._text_handlers.append(f)
        return f

    def on_transcript(self, f: Callable[[str, bool], Any]) -> Callable:
        """Called with ASR results (text, is_final)."""
        self._transcript_handlers.append(f)
        return f

    def on_mcp(self, f: Callable[[McpCall], Any]) -> Callable:
        """Called when the LLM calls an MCP tool (arguments are final, result still pending), with McpCall(server, tool, args)."""
        self._mcp_handlers.append(f)
        return f

    def on_picture(self, f: Callable[[Image], Any]) -> Callable:
        """Called with each camera picture sent to the language model (e.g. to blink an LED while the camera is used)."""
        self._picture_handlers.append(f)
        return f

    def on_metrics(self, f: Callable[[TurnMetrics], Any]) -> Callable:
        """Called after each turn with the latency of each stage (TurnMetrics). Also logged at DEBUG level."""
        self._metrics_handlers.append(f)
        return f

    def refusal(self, f: Callable[[str], Any]) -> Callable:
        """Called when the LLM declines to answer, with what the user said. Return text to have it spoken and added to history.

        If no handler is registered, the agent says nothing when it declines.
        """
        self._refusal_handler = f
        return f

    def on_connection(self, f: Callable[[bool], Any]) -> Callable:
        """Called when the network goes down (False) or comes back (True), e.g. to drive a status LED."""
        self._connection_handlers.append(f)
        return f

    def on_error(self, f: Callable[[ServiceError], Any]) -> Callable:
        """Called on errors with a ServiceError: kind is the type of error, component is the service (asr / llm / tts)."""
        self._error_handlers.append(f)
        return f

    def filter(self, f: Callable[[str], str]) -> Callable:
        """Transforms text before it is sent to TTS (e.g. to fix pronunciation). Runs in registration order, after the built-in filters."""
        self.filters.append(f)
        return f

    def context(self, f: Callable[[], Any]) -> Callable:
        """Called once per turn; the returned text (e.g. battery level, sensor readings) is shown to the LLM. Return nothing to skip."""
        self._context_provider = f
        return f

    async def _current_context(self) -> str | None:
        if self._context_provider is None:
            return None
        try:
            value = self._context_provider()
            if inspect.isawaitable(value):
                value = await value
        except Exception:
            log.exception("Context handler failed; skipping it this turn")
            return None
        return str(value).strip() if value else None

    # --- derived settings ---------------------------------------------------
    @property
    def system_prompt(self) -> str:
        return build_system_prompt(self.config.prompt, self.config.mode, vision=self.camera_on)

    def _tools(self) -> list[dict]:
        return self.commands.tool_definitions() if self.config.mode == "voice_control" else []

    # --- one response ---------------------------------------------------------
    @property
    def camera_on(self) -> bool:
        """Whether a picture is sent with each utterance (a camera is open and the LLM can see)."""
        return self._camera_on

    async def _open_camera(self) -> None:
        self._camera_on = False
        if self.peripherals is None or self.peripherals.camera is None:
            return
        if not self.llm.supports_vision:
            log.warning("%s cannot look at pictures; continuing without vision", type(self.llm).__name__)
            return
        try:
            await self.peripherals.open_camera()
        except NoCamera as e:
            log.warning("No camera (%s); continuing without vision. Pass Peripherals(camera=None) to hide this.", e)
            return
        self._camera_on = self.peripherals.has_camera
        if self._camera_on:
            log.info("Camera on: a picture is sent with each thing you say (Peripherals(camera=None) turns this off)")

    async def _take_picture(self) -> list[Image]:
        """The camera picture to send with this utterance, if the camera is on."""
        if not self._camera_on:
            return []
        try:
            pic = await self.peripherals.capture()
        except Exception:
            log.exception("Could not take a picture; answering without one")
            return []
        if pic is None:
            return []
        if not isinstance(pic, Image):
            pic = Image(bytes(pic))
        await _call(self._picture_handlers, pic)
        return [pic]

    def _forget_old_pictures(self) -> None:
        """Keep only the newest KEEP_PICTURES pictures in the conversation, so requests do not grow slow and expensive."""
        seen = 0
        for i in range(len(self.history) - 1, -1, -1):
            n = self.llm.image_count(self.history[i])
            if not n:
                continue
            if seen >= KEEP_PICTURES:
                self.history[i] = self.llm.without_images(self.history[i], "[earlier picture removed]")
            seen += n

    def _trim_memory(self) -> None:
        """Keep only the last N turns. Old thinking blocks are dropped by the API after trimming."""
        n = self.config.memory_turns
        if len(self._turn_starts) >= n > 0:
            cut = self._turn_starts[-(n - 1)] if n > 1 else len(self.history)
            del self.history[:cut]
            self._turn_starts = [s - cut for s in self._turn_starts if s >= cut]

    def _close_turn(self, keep: int, said: str, executed: list[str], note: str) -> None:
        """When a response does not finish normally, replace this turn with one plain-text assistant message.

        Only messages added by the LLM in this turn (after keep) are removed; earlier history is untouched (append-only).
        """
        del self.history[keep:]
        parts = [said.strip()] if said.strip() else []
        if executed:
            parts.append(f" [commands executed: {', '.join(executed)}]")
        parts.append(note)
        self.history.append(self.llm.assistant_text_message("".join(parts)))

    async def respond(self, text: str, *, speak: bool = True) -> str:
        """Use text in place of one spoken utterance. It goes through exactly the same flow as voice and returns the reply.

        Equivalent to one open plus close: no open() needed, and the entrance state is not affected.
        If the agent is already answering, that answer is interrupted and this text is answered instead.
        interrupt() can stop it; it then returns the part the user has already heard.
        With speak=False, or without audio, nothing is spoken (useful for text-only testing).
        """
        if not self._running:
            raise RuntimeError("VoiceAgent is not running: use it while run() is active, or inside async with agent:")
        await self._stop_response()
        result: dict[str, str] = {}
        task = asyncio.create_task(self._turn(text, speak, {"start": time.perf_counter()}, result))
        self._response = task
        try:
            reply = await task
        except asyncio.CancelledError:
            if task in self._interrupted:       # stopped by interrupt() or a newer respond(): return what was heard
                return result.get("heard", "")
            task.cancel()                       # the caller of respond() itself was cancelled
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
            raise
        except Exception as e:   # same as voice: call on_error, go offline on network errors, and re-raise to the caller
            await self._report_error(e, "llm")
            raise
        finally:
            if self._response is task:
                self._response = None
        return reply

    async def _turn(self, text: str, speak: bool, timing: dict, result: dict | None = None) -> str:
        """One response: a user utterance -> LLM -> TTS. Both voice and respond() go through here."""
        ctx = await self._current_context()   # get context and the picture first, so adding to history is not interrupted by an await
        pictures = await self._take_picture()
        self._trim_memory()
        start = len(self.history)
        self.history.append(self.llm.user_message(text, pictures))
        self._turn_starts.append(start)
        if pictures:
            self._forget_old_pictures()
        if ctx:
            self.history.append(self.llm.context_message(ctx))
        keep = len(self.history)

        speaking = speak and self.peripherals is not None
        queue: asyncio.Queue[tuple[str, bool] | None] = asyncio.Queue()
        playback = _Playback()
        speaker = asyncio.create_task(self._speak(queue, timing, playback)) if speaking else None
        said: list[str] = []
        executed: list[str] = []

        def to_speech(t: str, filler: bool = False) -> None:
            if speaking:
                queue.put_nowait((t, filler))

        # Filler: if nothing has been said after filler_after_ms, say one line first (at most once per turn)
        out = self.config.output
        filler: dict[str, Any] = {"task": None, "used": not (speaking and out.filler)}

        async def _filler_timer() -> None:
            await asyncio.sleep(out.filler_after_ms / 1000)
            filler["used"] = True
            timing["filler"] = True
            to_speech(out.filler, filler=True)

        def arm_filler() -> None:
            if not filler["used"] and filler["task"] is None:
                filler["task"] = asyncio.create_task(_filler_timer())

        def disarm_filler() -> None:
            if filler["task"] is not None:
                filler["task"].cancel()
                filler["task"] = None

        try:
            arm_filler()
            timing["request"] = time.perf_counter()
            for _ in range(self.config.max_tool_rounds):
                calls: list[ToolCall] = []
                done: Done | None = None
                async for ev in self.llm.respond(
                    self.history, system=self.system_prompt, tools=self._tools(),
                    effort=self.config.effort, mcp=self.mcp,
                ):
                    if isinstance(ev, TextDelta):
                        disarm_filler()
                        timing.setdefault("first_text", time.perf_counter())
                        said.append(ev.text)
                        to_speech(ev.text)
                        await _call(self._text_handlers, ev.text)
                    elif isinstance(ev, McpCall):   # a cloud tool started; this may take a while
                        arm_filler()
                        await _call(self._mcp_handlers, ev)
                    elif isinstance(ev, ToolCall):
                        calls.append(ev)
                    elif isinstance(ev, Done):
                        done = ev
                assert done is not None, "LLM provider did not send Done"

                disarm_filler()
                if done.stop_reason == "refusal":
                    reply = await self._refusal_reply(text)
                    if reply:
                        said.append(reply)
                        to_speech(reply)
                        await _call(self._text_handlers, reply)
                    self._close_turn(keep, "", executed, reply or "[declined to answer]")
                    break
                self.history.append(done.message)
                if done.stop_reason == "pause_turn":   # a cloud tool ran long; continue the turn
                    arm_filler()
                    continue
                if not calls:
                    break
                arm_filler()
                results = [await self.commands.execute(c) for c in calls]
                executed += [f"{c.name}{json.dumps(c.args, ensure_ascii=False)}" for c in calls]
                self.history.append(self.llm.tool_results_message(results))
                self._forget_old_pictures()
            else:
                self._close_turn(keep, "".join(said), executed, " [tool call limit reached]")
        except asyncio.CancelledError:
            if speaker:
                speaker.cancel()
            # If audio was played, record only what the user actually heard (the LLM is much faster than playback)
            heard = playback.heard(self._speech_rate) if speaking else "".join(said)
            self._close_turn(keep, heard, executed, "... [interrupted by the user]")
            if result is not None:
                result["heard"] = heard
            raise
        except Exception as e:
            if speaker:
                speaker.cancel()
            self._close_turn(keep, "".join(said), executed, " [an error occurred]")
            raise classify(e, "llm") from e
        finally:
            disarm_filler()

        if speaker:
            queue.put_nowait(None)
            try:
                await speaker
            except asyncio.CancelledError:   # interrupted during playback: record only what was heard
                heard = playback.heard(self._speech_rate)
                self._close_turn(keep, heard, executed, "... [interrupted by the user]")
                if result is not None:
                    result["heard"] = heard
                raise
            except Exception as e:   # a TTS failure does not change the conversation history
                await self._report_error(classify(e, "tts"))
            else:
                self._learn_speech_rate(playback)
        await self._emit_metrics(timing)
        return "".join(said)

    async def _refusal_reply(self, text: str) -> str | None:
        if self._refusal_handler is None:
            return None
        try:
            r = self._refusal_handler(text)
            if inspect.isawaitable(r):
                r = await r
        except Exception:
            log.exception("Refusal handler failed")
            return None
        return str(r).strip() if r else None

    async def _emit_metrics(self, t: dict) -> None:
        def ms(a: str, b: str) -> float | None:
            return (t[b] - t[a]) * 1000 if a in t and b in t else None

        start = "speech_end" if "speech_end" in t else "start"
        m = TurnMetrics(
            endpoint_ms=ms("speech_end", "detected"),
            asr_ms=ms("detected", "text"),
            llm_ms=ms("request", "first_text"),
            tts_ms=ms("first_text", "first_audio"),
            total_ms=ms(start, "first_audio"),
            filler=bool(t.get("filler")),
        )
        log.debug("Latency: %s", m.summary())
        await _call(self._metrics_handlers, m)

    async def _speak(self, queue: asyncio.Queue, timing: dict, playback: _Playback) -> None:
        """Chunk text into sentences, apply filters, send to TTS, play the audio, and track how much was played (used on interrupt)."""
        chunker = SentenceChunker(ChunkConfig())

        def prepare(raw: str, filler: bool = False) -> str:
            spoken = raw
            for f in self.filters:
                spoken = f(spoken)
            spoken = spoken.strip()
            if spoken:
                playback.pieces.append((raw, text_units(spoken), filler))
            return spoken

        async def pieces():
            while (item := await queue.get()) is not None:
                text, filler = item
                if filler:   # filler is its own piece, never mixed with LLM text
                    for raw in (chunker.flush(), text):
                        if raw and (p := prepare(raw, raw is text)):
                            yield p
                    continue
                for raw in chunker.feed(text):
                    if p := prepare(raw):
                        yield p
            if (raw := chunker.flush()) and (p := prepare(raw)):
                yield p

        rate = self.tts.sample_rate
        try:
            async for pcm in self.tts.stream(pieces()):
                timing.setdefault("first_audio", time.perf_counter())
                await self.peripherals.play(pcm, rate)
                playback.played_ms += len(pcm) / 2 / rate * 1000
        except asyncio.CancelledError:   # interrupted: silence the speaker now, not after its buffer has played
            with contextlib.suppress(Exception):
                await self.peripherals.clear()
            raise
        # Wait for audio still in the output buffer, so listening does not resume while the speaker is playing
        await self.peripherals.drain()

    def _learn_speech_rate(self, playback: _Playback) -> None:
        """Calibrate the speech rate estimate from a fully played response."""
        units = sum(u for _, u, _ in playback.pieces)
        if units >= 10 and playback.played_ms >= 1000:
            measured = units / (playback.played_ms / 1000)
            self._speech_rate = 0.7 * self._speech_rate + 0.3 * measured

    async def _report_error(self, e: Exception, component: str | None = None) -> None:
        err = classify(e, component)
        log.error("%s", err, exc_info=err.__cause__ if err.kind == "unknown" else None)
        await _call(self._error_handlers, err)
        if err.kind == "network":
            await self._go_offline()

    # --- offline and recovery -------------------------------------------------
    async def _go_offline(self) -> None:
        if not self.online:
            return
        self.online = False
        log.warning("Network is down; checking every %.0f seconds", NETWORK_CHECK_S)
        await _call(self._connection_handlers, False)
        await self._close_connections()   # old connections may be dead; they are rebuilt on recovery
        if self._running and (self._network_watch is None or self._network_watch.done()):
            self._network_watch = asyncio.create_task(self._watch_network())

    async def _close_connections(self) -> None:
        for p in (self._asr, self._tts):
            if p is not None:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(p.close(), 2)

    async def _watch_network(self) -> None:
        while not self.online:
            await asyncio.sleep(NETWORK_CHECK_S)
            try:
                await asyncio.gather(*(p.warmup() for p in self._providers()))
            except Exception as e:
                err = classify(e)
                if err.kind != "network":   # reachable, but something else is wrong (e.g. the key): report it on next use
                    log.error("%s", err)
                    self._set_online()
                continue
            self._set_online()

    def _set_online(self) -> None:
        if self.online:
            return
        self.online = True
        log.info("Network is back")
        t = asyncio.ensure_future(_call(self._connection_handlers, True))
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    async def _respond_safe(self, text: str, timing: dict | None = None) -> None:
        try:
            await self._turn(text, True, timing or {"start": time.perf_counter()})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            await self._report_error(e, "llm")

    # --- entrance -------------------------------------------------------------
    def open(self, *, keep_open: bool = False) -> None:
        """Open the entrance: start listening to the user. Safe to call from any thread (e.g. a button callback).

        keep_open=False: close automatically after one utterance.
        keep_open=True: keep listening for a continuous conversation until close() is called.
        The agent does not listen while it is speaking; it resumes when it has finished.
        """
        self._threadsafe(self._set_open, keep_open)

    def close(self, *, discard: bool = False) -> None:
        """Close the entrance: stop listening. Safe to call from any thread.

        If the user is mid-utterance, what was said so far is submitted right away; with discard=True it is dropped.
        This does not stop the agent from speaking; use interrupt() for that.
        """
        self._threadsafe(self._set_closed, discard)

    @property
    def is_open(self) -> bool:
        """Whether the entrance is open."""
        return self._open

    @property
    def speaking(self) -> bool:
        """Whether the agent is answering (from the start of the response until the audio finishes)."""
        return self._response is not None and not self._response.done()

    def _set_open(self, keep_open: bool) -> None:
        self._open, self._keep_open, self._close_request = True, keep_open, None

    def _set_closed(self, discard: bool) -> None:
        if self._open:
            self._close_request = "discard" if discard else "submit"
        self._open = False

    def _threadsafe(self, f: Callable, *args: Any) -> None:
        loop = self._loop
        if loop is None or not loop.is_running():
            f(*args)
            return
        try:
            same = asyncio.get_running_loop() is loop
        except RuntimeError:
            same = False
        if same:
            f(*args)
        else:
            loop.call_soon_threadsafe(f, *args)

    # --- interrupt ------------------------------------------------------------
    def interrupt(self) -> None:
        """Stop the current response: stops the LLM and TTS and stops playback. Safe to call from any thread.

        The history records only the part the user has heard, marked as interrupted.
        """
        self._threadsafe(self._cancel_response)

    def _cancel_response(self) -> None:
        if self.speaking:
            self._interrupted.add(self._response)
            self._response.cancel()

    async def _stop_response(self) -> None:
        if self.speaking:
            self._interrupted.add(self._response)
            self._response.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._response
        self._response = None

    # --- lifecycle ------------------------------------------------------------
    def run(self) -> None:
        """Start the agent and run until stop() or Ctrl+C. It starts listening only after open() is called."""
        try:
            asyncio.run(self.run_async())
        except KeyboardInterrupt:
            pass

    async def run_async(self) -> None:
        """Async version of run(), for programs that already have an event loop."""
        await self._start()
        try:
            waits = {asyncio.ensure_future(self._stop_event.wait())}
            if self._listener is not None:
                waits.add(self._listener)
            done, pending = await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                if t is not self._listener:
                    t.cancel()
            if self._listener in done:
                self._listener.result()   # re-raise audio input errors
        finally:
            await self._shutdown()

    async def __aenter__(self) -> VoiceAgent:
        """async with agent: starts the agent and stops it on exit. Handy for tests, or programs that do other work meanwhile."""
        await self._start()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self._shutdown()

    def stop(self) -> None:
        """End run(): stop the response and close connections and audio devices. Safe to call from any thread.

        Once audio is closed, your own loops reading audio.frames() end as well.
        """
        self._threadsafe(self._request_stop)

    def _request_stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()

    def _providers(self) -> list:
        """The services this run uses: only the LLM when there is no audio."""
        return [self.llm, self.asr, self.tts] if self.peripherals is not None else [self.llm]

    async def _start(self) -> None:
        """Initialize: check settings, open all connections up front, and with audio, open the microphone and speaker and start listening."""
        if self._running:
            raise RuntimeError("VoiceAgent is already running")
        for p in self._providers():   # check settings at startup instead of when the user first speaks
            p.validate()
        if self.mcp and not self.llm.supports_mcp:
            raise ConfigError(f"{type(self.llm).__name__} does not support MCP")
        self.commands.vision = self.llm.supports_vision
        self._loop = asyncio.get_running_loop()
        self._stop_event = asyncio.Event()
        self._running = True
        self.online = True   # a previous run may have ended offline
        try:
            await asyncio.gather(*(p.warmup() for p in self._providers()))   # open connections up front
        except Exception as e:
            err = classify(e)
            if not err.retryable:   # e.g. a bad key: stop now rather than let the user talk to an agent that never answers
                await self._shutdown()
                raise err from e
            await self._report_error(err)   # network problem: go offline and reconnect automatically when it is back
        if self.peripherals is not None:
            try:   # open the devices up front: device errors show at startup, and the first reply plays without delay
                await self.peripherals.open(self.tts.sample_rate)
                await self._open_camera()
            except BaseException:
                await self._shutdown()
                raise
            self._listener = asyncio.create_task(self._listen())

    async def _shutdown(self) -> None:
        if not self._running:
            return
        if self._listener is not None:
            self._listener.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._listener
        self._listener = None
        if self._network_watch:
            self._network_watch.cancel()
        await self._stop_response()
        await self._close_connections()
        if self.peripherals is not None:
            with contextlib.suppress(Exception):
                await self.peripherals.close()
        self._camera_on = False
        self._running = False
        self._loop = None
        self._stop_event = None
        self._open = False

    async def _listen(self) -> None:
        vad = VAD()
        preroll: deque[bytes] = deque(maxlen=PREROLL_MS // FRAME_MS)
        speech_run = 0
        utter: _Utterance | None = None
        log.debug("Ready (mode: %s); listening starts after open()", self.config.mode)

        async for frame in self.peripherals.frames():
            is_speech = vad.is_speech(frame)
            if utter is None:
                self._close_request = None   # nothing said yet, so close() needs no extra handling
                if self.speaking:
                    preroll.clear()          # half-duplex: ignore sound (including echo) while the agent speaks
                    speech_run = 0
                    continue
                preroll.append(frame)
                if not self._open or not self.online:
                    speech_run = 0
                    continue
                speech_run = speech_run + FRAME_MS if is_speech else 0
                if speech_run >= SPEECH_START_MS:
                    utter = _Utterance(self, list(preroll))
                    preroll.clear()
                    speech_run = 0
                continue

            utter.feed(frame)
            if is_speech:
                utter.last_speech = time.perf_counter()
                utter.silence_ms = 0
                utter.asr_end = False   # the user spoke again, so the earlier end-of-turn signal no longer applies
            else:
                utter.silence_ms += FRAME_MS

            request, self._close_request = self._close_request, None
            if request == "discard":
                utter.cancel()
                utter = None
            elif request == "submit" or self.turn.is_done(utter.text, utter.silence_ms, utter.asr_end):
                if not self._keep_open:
                    self._open = False   # close automatically after one utterance
                timing = {"speech_end": utter.last_speech, "detected": time.perf_counter()}
                text = await utter.finish()
                timing["text"] = timing["start"] = time.perf_counter()
                utter = None
                if text.strip():
                    self._response = asyncio.create_task(self._respond_safe(text, timing))


class _Utterance:
    """One user utterance: audio is streamed to ASR as it arrives."""

    def __init__(self, agent: VoiceAgent, preroll: list[bytes]):
        self.s = agent
        self.asr_end = False
        self.last_speech = time.perf_counter()
        self.q: asyncio.Queue[bytes | None] = asyncio.Queue()
        for f in preroll:
            self.q.put_nowait(f)
        self.finals: list[str] = []
        self.interim = ""
        self.silence_ms = 0
        self.task = asyncio.create_task(self._consume())

    @property
    def text(self) -> str:
        return "".join(self.finals) + self.interim

    def feed(self, frame: bytes) -> None:
        self.q.put_nowait(frame)

    async def _audio(self):
        while (f := await self.q.get()) is not None:
            yield f

    async def _consume(self) -> None:
        try:
            async for t in self.s.asr.stream(self._audio()):
                if t.is_final:
                    if t.text:
                        self.finals.append(t.text)
                    self.interim = ""
                else:
                    self.interim = t.text
                if t.end_of_turn:
                    self.asr_end = True
                await _call(self.s._transcript_handlers, t.text, t.is_final)
        except Exception as e:
            await self.s._report_error(e, "asr")

    async def finish(self, timeout: float = 5.0) -> str:
        self.q.put_nowait(None)
        if not self.asr_end:   # ASR already gave its final result, so skip the wait
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(asyncio.shield(self.task), timeout)
        return self.text

    def cancel(self) -> None:
        self.q.put_nowait(None)
        self.task.cancel()


class _Playback:
    """Playback record of one response: each piece of text sent to TTS, and how long has been played.

    TTS does not say which audio belongs to which text, so each piece's length is estimated from the speech rate,
    and what the user heard is judged sentence by sentence (only fully played sentences count).
    """

    TOLERANCE_MS = 250

    def __init__(self) -> None:
        self.pieces: list[tuple[str, int, bool]] = []   # (original text, text units, is filler)
        self.played_ms = 0.0

    def heard(self, rate: float) -> str:
        out: list[str] = []
        end = 0.0
        for raw, units, filler in self.pieces:
            end += units / rate * 1000
            if end > self.played_ms + self.TOLERANCE_MS:
                break
            if not filler:
                out.append(raw)
        return _join(out)


def _join(pieces: list[str]) -> str:
    """Join chunked sentences back together: no space around CJK text, a space between other words."""
    text = ""
    for p in pieces:
        if text and not (is_cjk(text[-1]) or is_cjk(p[0]) or text[-1] in "，。！？；：、"):
            text += " "
        text += p
    return text
