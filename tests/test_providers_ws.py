"""Connection reuse, tested against local fake WebSocket servers (no real API keys needed)."""
import asyncio
import base64
import json

import pytest
from websockets.asyncio.server import serve

from loqux import ElevenLabsASR, ElevenLabsTTS


async def _audio(n=3):
    for _ in range(n):
        yield b"\x00" * 640
        await asyncio.sleep(0)


@pytest.fixture
async def stt_server():
    """Simulates ElevenLabs realtime STT: interim result on audio, final result on commit. Returns Simplified Chinese, like the real API."""
    state = {"connections": 0, "commits": 0, "urls": []}

    async def handler(ws):
        state["connections"] += 1
        state["urls"].append(ws.request.path)
        await ws.send(json.dumps({"message_type": "session_started", "session_id": "x"}))
        got_audio = False
        async for msg in ws:
            data = json.loads(msg)
            if data["message_type"] != "input_audio_chunk":   # the real API rejects anything else
                await ws.send(json.dumps({"message_type": "error",
                                          "error": f"Unexpected message type: {data['message_type']}"}))
                continue
            assert base64.b64decode(data["audio_base_64"])
            if data.get("commit"):
                state["commits"] += 1
                got_audio = False
                await ws.send(json.dumps({"message_type": "committed_transcript", "text": "开灯"}))
            elif not got_audio:
                got_audio = True
                await ws.send(json.dumps({"message_type": "partial_transcript", "text": "开",
                                          "turn_probability": 0.1}))

    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        yield f"ws://127.0.0.1:{port}", state


async def test_elevenlabs_asr_reuses_connection(stt_server):
    url, state = stt_server
    asr = ElevenLabsASR(api_key="test", language="zh", secondary_languages=["en"], keyterms=["小白"])
    asr.URL = url
    await asr.warmup()
    for _ in range(3):
        results = [t async for t in asr.stream(_audio(10))]
        assert [(t.text, t.is_final, t.end_of_turn) for t in results] == [("開", False, False), ("開燈", True, True)]   # language="zh" converts to Traditional
    assert state["connections"] == 1 and state["commits"] == 3
    url_sent = state["urls"][0]
    for part in ("model_id=scribe_v3_live", "commit_strategy=turn_prediction", "language_code=zh",
                 "secondary_languages=en", "audio_format=pcm_16000"):
        assert part in url_sent
    await asr.close()


async def test_elevenlabs_asr_no_commit_when_turn_already_committed(stt_server):
    """If turn prediction already committed, no commit is sent at the end and there is no wait."""
    url, state = stt_server
    asr = ElevenLabsASR(api_key="test")
    asr.URL = url
    ws = await asr._connection()

    async def audio_then_commit():
        yield b"\x00" * 3200
        await asyncio.sleep(0.05)
        await ws.send(json.dumps({"message_type": "input_audio_chunk", "commit": True,   # server-side commit
                                  "audio_base_64": base64.b64encode(b"\x00" * 640).decode()}))
        await asyncio.sleep(0.1)

    results = [t async for t in asr.stream(audio_then_commit())]
    assert results[-1].is_final and state["commits"] == 1
    await asr.close()


async def test_elevenlabs_asr_waits_for_the_services_own_commit(stt_server):
    """When the audio ends just before turn prediction commits, no manual commit is sent.
    A manual commit right after the service's own is throttled and closes the session."""
    url, state = stt_server
    asr = ElevenLabsASR(api_key="test")
    asr.URL = url
    ws = await asr._connection()

    async def audio():
        yield b"\x00" * 3200
        await asyncio.sleep(0.05)

    async def service_commits_soon():   # turn prediction commits 150 ms after our audio ends
        await asyncio.sleep(0.2)
        await ws.send(json.dumps({"message_type": "input_audio_chunk", "commit": True,
                                  "audio_base_64": base64.b64encode(b"\x00" * 640).decode()}))

    task = asyncio.create_task(service_commits_soon())
    results = [t async for t in asr.stream(audio())]
    await task
    assert results[-1].is_final and state["commits"] == 1
    await asr.close()


async def test_elevenlabs_asr_ignores_commit_throttled():
    asr = ElevenLabsASR(api_key="test")
    assert asr._parse(json.dumps({"message_type": "commit_throttled",
                                  "error": "Session must receive more audio before committing."})) is None


def test_verbose_logging_keeps_libraries_quiet():
    import logging

    from loqux.cli import _setup_logging
    root = logging.getLogger()
    saved = root.handlers[:], root.level
    root.handlers.clear()
    try:
        _setup_logging(True)
        assert logging.getLogger("loqux").getEffectiveLevel() == logging.DEBUG
        for name in ("websockets.client", "httpcore", "anthropic._base_client"):
            assert logging.getLogger(name).getEffectiveLevel() >= logging.WARNING
    finally:
        root.handlers[:], root.level = saved[0], saved[1]
        logging.getLogger("loqux").setLevel(logging.NOTSET)


async def test_elevenlabs_asr_converts_to_traditional(stt_server):
    pytest.importorskip("opencc")
    url, _ = stt_server
    asr = ElevenLabsASR(api_key="test", opencc="s2twp")
    asr.URL = url
    results = [t async for t in asr.stream(_audio(8))]
    assert [t.text for t in results] == ["開", "開燈"]
    await asr.close()


async def test_elevenlabs_asr_reconnects_after_cancel(stt_server):
    url, state = stt_server
    asr = ElevenLabsASR(api_key="test")
    asr.URL = url

    async def endless():
        while True:
            yield b"\x00" * 640
            await asyncio.sleep(0.01)

    async def consume():
        async for _ in asr.stream(endless()):
            pass

    task = asyncio.create_task(consume())
    await asyncio.sleep(0.15)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    results = [t async for t in asr.stream(_audio())]   # the next utterance reconnects automatically
    assert results[-1].text == "开灯"
    assert state["connections"] == 2
    await asr.close()


async def test_elevenlabs_asr_auth_error(stt_server):
    from loqux import ServiceError

    async def handler(ws):
        await ws.send(json.dumps({"message_type": "error", "error": "auth_error"}))
        await asyncio.sleep(1)

    async with serve(handler, "127.0.0.1", 0) as server:
        asr = ElevenLabsASR(api_key="bad")
        asr.URL = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        with pytest.raises(ServiceError) as e:
            [t async for t in asr.stream(_audio())]
        assert e.value.kind == "auth" and e.value.component == "asr"


@pytest.fixture
async def elevenlabs_server():
    state = {"connections": 0, "closed_contexts": []}

    async def handler(ws):
        state["connections"] += 1
        async for msg in ws:
            data = json.loads(msg)
            ctx = data.get("context_id")
            if data.get("close_context"):
                state["closed_contexts"].append(ctx)
                await ws.send(json.dumps({"contextId": ctx, "isFinal": True}))
            elif data.get("text", "").strip():
                for _ in range(len(data["text"].strip())):
                    await ws.send(json.dumps({"contextId": ctx,
                                              "audio": base64.b64encode(b"\x01\x00" * 160).decode()}))
                    await asyncio.sleep(0.005)

    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        yield f"ws://127.0.0.1:{port}/v1/text-to-speech", state


async def _texts(*pieces):
    for p in pieces:
        yield p


async def test_elevenlabs_reuses_connection(elevenlabs_server):
    url, state = elevenlabs_server
    tts = ElevenLabsTTS(api_key="test", voice_id="v")
    tts.URL = url
    for _ in range(3):
        chunks = [c async for c in tts.stream(_texts("Hello.", "Nice weather today."))]
        assert len(chunks) == len("Hello.") + len("Nice weather today.")
    assert state["connections"] == 1
    assert len(state["closed_contexts"]) == 3
    await tts.close()


async def test_elevenlabs_interrupt_ignores_old_context(elevenlabs_server):
    url, state = elevenlabs_server
    tts = ElevenLabsTTS(api_key="test", voice_id="v")
    tts.URL = url

    playing = asyncio.Event()

    async def first():
        async for _ in tts.stream(_texts("This is a very, very, very long answer.")):
            playing.set()
            await asyncio.sleep(1)

    task = asyncio.create_task(first())
    await playing.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    chunks = [c async for c in tts.stream(_texts("OK."))]   # late audio from the old context is not mixed in
    assert len(chunks) == len("OK.")
    assert state["connections"] == 1
    await tts.close()


async def test_tts_server_error_is_classified():
    from loqux import ServiceError

    async def handler(ws):
        async for msg in ws:
            data = json.loads(msg)
            if data.get("text", "").strip():
                await ws.send(json.dumps({"error": "quota_exceeded", "message": "You have exceeded your quota"}))

    async with serve(handler, "127.0.0.1", 0) as server:
        tts = ElevenLabsTTS(api_key="k", voice_id="v")
        tts.URL = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1/text-to-speech"
        with pytest.raises(ServiceError) as e:
            [c async for c in tts.stream(_texts("Hello."))]
        assert e.value.kind == "quota" and e.value.component == "tts"
        await tts.close()


async def test_tts_times_out_when_server_is_silent(monkeypatch):
    import loqux.providers.elevenlabs_tts as mod
    from loqux.errors import classify

    monkeypatch.setattr(mod, "REPLY_TIMEOUT_S", 0.3)

    async def handler(ws):   # the connection stays up but never replies (e.g. a half-dead network)
        async for _ in ws:
            pass

    async with serve(handler, "127.0.0.1", 0) as server:
        tts = ElevenLabsTTS(api_key="k", voice_id="v")
        tts.URL = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1/text-to-speech"
        with pytest.raises(TimeoutError) as e:
            [c async for c in tts.stream(_texts("Hello."))]
        assert classify(e.value, "tts").kind == "network"
        await tts.close()


async def test_connect_refused_is_network_error():
    from loqux.errors import classify

    asr = ElevenLabsASR(api_key="k")
    asr.URL = "ws://127.0.0.1:1"   # a port nobody listens on
    with pytest.raises(OSError) as e:
        await asr.warmup()
    assert classify(e.value, "asr").kind == "network"


async def test_http_401_handshake_is_auth_error():
    from websockets.asyncio.server import serve as wserve
    from websockets.datastructures import Headers
    from websockets.http11 import Response

    from loqux.errors import classify

    def reject(conn, request):
        return Response(401, "Unauthorized", Headers(), b"invalid api key")

    async with wserve(lambda ws: None, "127.0.0.1", 0, process_request=reject) as server:
        asr = ElevenLabsASR(api_key="bad")
        asr.URL = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        with pytest.raises(Exception) as e:
            await asr.warmup()
        assert classify(e.value, "asr").kind == "auth"


def test_opencc_auto_for_chinese():
    assert ElevenLabsASR(api_key="t", language="zh").opencc == "s2twp"
    assert ElevenLabsASR(api_key="t", language="cmn").opencc == "s2twp"
    assert ElevenLabsASR(api_key="t", language="zh", opencc=None).opencc is None
    assert ElevenLabsASR(api_key="t", language="en").opencc is None
    assert ElevenLabsASR(api_key="t").opencc is None


def test_tts_language_is_sent_as_language_code():
    assert "language_code=zh" in ElevenLabsTTS(api_key="k", voice_id="v", language="zh")._url()
    assert "language_code" not in ElevenLabsTTS(api_key="k", voice_id="v")._url()


async def test_tts_long_pause_between_sentences_is_not_a_timeout(elevenlabs_server, monkeypatch):
    """A slow command or MCP call between two sentences must not look like a broken connection."""
    import loqux.providers.elevenlabs_tts as mod

    monkeypatch.setattr(mod, "REPLY_TIMEOUT_S", 0.3)
    url, _ = elevenlabs_server
    tts = ElevenLabsTTS(api_key="test", voice_id="v")
    tts.URL = url

    async def slow_texts():
        yield "Moving now."
        await asyncio.sleep(0.8)   # longer than the timeout, with no audio owed
        yield "Done."

    chunks = [c async for c in tts.stream(slow_texts())]
    assert len(chunks) == len("Moving now.") + len("Done.")
    await tts.close()


async def test_elevenlabs_asr_reconnects_when_service_closed_the_session(stt_server):
    """After the service closes the session (e.g. a throttled commit), the next utterance starts a new one."""
    url, state = stt_server
    asr = ElevenLabsASR(api_key="test")
    asr.URL = url
    ws = await asr._connection()

    class ClosedOnRecv:   # the close frame has arrived but the state has not been updated yet
        state = ws.state

        async def recv(self):
            from websockets.exceptions import ConnectionClosedOK
            from websockets.frames import Close
            raise ConnectionClosedOK(Close(1000, ""), Close(1000, ""), True)

        async def close(self):
            pass

    asr._ws = ClosedOnRecv()
    results = [t async for t in asr.stream(_audio(10))]
    assert results[-1].is_final and results[-1].text == "开灯"
    assert state["connections"] == 2
    await ws.close()
    await asr.close()
