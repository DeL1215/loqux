import asyncio
import time
from typing import Literal

import pytest

from loqux.agent import VoiceAgent
from loqux.chunker import SentenceChunker
from loqux.config import ChunkConfig, TurnConfig
from loqux.peripherals import Peripherals
from loqux.providers.fake import FakeASR, FakeLLM, FakeTTS
from loqux.turn import TurnDetector


class until:
    """In a script: keep sending silence until condition() is true. Clocks differ between systems; events do not."""

    def __init__(self, condition):
        self.condition = condition


class ScriptMic:
    """A test microphone: yields the audio in script in order; callables in the script are called (e.g. agent.open)."""

    def __init__(self, script, tail):
        self.script, self.tail = list(script), tail

    async def frames(self):
        await asyncio.sleep(0)
        for item in self.script:
            if isinstance(item, until):
                end = time.perf_counter() + 5
                while not item.condition():
                    assert time.perf_counter() < end, "the script waited too long"
                    yield b"\x00" * 640
                    await asyncio.sleep(0.002)
                continue
            if callable(item):
                item()
                continue
            yield item
            await asyncio.sleep(0.002)
        await asyncio.sleep(self.tail)


class FakeSpeaker:
    """A test speaker: counts the audio it is given."""

    def __init__(self, play_speed=0.0):
        self.received = 0
        self.play_speed = play_speed   # > 0: playback takes time (real duration x play_speed)

    async def play(self, pcm, sample_rate):
        if self.play_speed:
            await asyncio.sleep(len(pcm) / 2 / sample_rate * self.play_speed)
        self.received += len(pcm)


class ScriptAudio(Peripherals):
    """Test peripherals built from your own devices, the same way users plug in theirs."""

    def __init__(self, script=(), tail=0.3, play_speed=0.0, camera=None):
        super().__init__(microphone=ScriptMic(script, tail), speaker=FakeSpeaker(play_speed), camera=camera)

    @property
    def received(self):
        return self.speaker.received


def make_session(llm_cfg=None, **kw):
    tts = FakeTTS()
    llm = FakeLLM(**(llm_cfg or {}))
    s = VoiceAgent(asr=FakeASR(), llm=llm, tts=tts, peripherals=ScriptAudio(), env_file=None, **kw)
    return s, llm, tts


# --- chunker ---------------------------------------------------------------
def test_chunker_first_chunk_cuts_at_comma():
    c = SentenceChunker(ChunkConfig())
    assert c.feed("好的沒問題，我現在就往前走一公尺。然後") == ["好的沒問題，", "我現在就往前走一公尺。"]
    assert c.flush() == "然後"


def test_chunker_merges_short_pieces_and_keeps_decimals():
    c = SentenceChunker(ChunkConfig())
    out = c.feed("溫度是 3.5 度，")
    assert out == ["溫度是 3.5 度，"]
    assert c.feed("好。今天天氣很好，") == []      # too short, no cut
    assert c.feed("適合出門散步。") == ["好。今天天氣很好，適合出門散步。"]


def test_chunker_forces_cut_when_too_long():
    c = SentenceChunker(ChunkConfig(max_chars=10, first_chunk_min_chars=100, min_chars=3))
    assert c.feed("一二三四五六七八九十十一") == ["一二三四五六七八九十"]


# --- turn detection --------------------------------------------------------
def test_turn_detector_uses_asr_signal():
    t = TurnDetector(TurnConfig())
    assert not t.is_done("turn on the light", 100, asr_end_of_turn=True)   # not quiet long enough locally
    assert t.is_done("turn on the light", 200, asr_end_of_turn=True)
    assert t.is_done("幫我開燈", 200, asr_end_of_turn=True)
    assert not t.is_done("Hola, ¿cómo estás?", 500)      # no ASR signal -> wait for silence_ms
    assert t.is_done("Hola, ¿cómo estás?", 800)
    assert not t.is_done("", 300, asr_end_of_turn=True)   # no text yet
    assert t.is_done("", 800)                             # noise only: end the segment (it is discarded later)


# --- commands --------------------------------------------------------------
def test_command_schema_is_strict():
    s, _, _ = make_session()

    @s.command
    def move(direction: Literal["forward", "back"], distance_m: float = 1.0):
        """Move."""

    (tool,) = s.commands.tool_definitions()
    schema = tool["input_schema"]
    assert tool["description"] == "Move."
    assert schema["additionalProperties"] is False
    assert schema["properties"]["direction"]["enum"] == ["forward", "back"]
    assert "title" not in schema and "default" not in schema["properties"]["distance_m"]


async def test_voice_only_has_no_tools_and_speaks():
    s, llm, tts = make_session({"reply": "你好，我是小白。很高興認識你。"})

    @s.command
    def move(direction: str): ...

    async with s:
        reply = await s.respond("你好")
        assert reply == "你好，我是小白。很高興認識你。"
        assert llm.requests[0]["tools"] == []
        assert tts.spoken == ["你好，我是小白。", "很高興認識你。"]
        assert s.peripherals.received > 0


async def test_voice_control_dispatches_command():
    s, llm, _ = make_session(
        {"reply": "好，往前走。", "tool": "move", "tool_args": {"direction": "forward", "distance_m": 1}},
        mode="voice_control",
    )
    got = []

    @s.command
    def move(direction: Literal["forward", "back"], distance_m: float): ...

    @s.on_command
    def handler(cmd):
        got.append(cmd)

    async with s:
        await s.respond("往前走一公尺")
        await asyncio.sleep(0)   # non-blocking commands run in the background
        assert got[0].name == "move" and got[0].args == {"direction": "forward", "distance_m": 1.0}
        assert len(llm.requests) == 2                 # the LLM answers again after the tool result is sent back
        assert [m["role"] for m in s.history] == ["user", "assistant", "user", "assistant"]


async def test_invalid_command_args_return_error_to_llm():
    s, llm, _ = make_session({"tool": "move", "tool_args": {"direction": "up"}}, mode="voice_control")

    @s.command
    def move(direction: Literal["forward", "back"]): ...

    async with s:
        await s.respond("飛起來")
        tool_result = s.history[2]["content"][0]
        assert tool_result["is_error"] is True


async def test_effort_and_time_based_filler():
    # Slow answer -> filler first
    s, llm, tts = make_session({"reply": "好的。", "delay": 0.1}, effort="high",
                               output={"filler": "我想一下。", "filler_after_ms": 50})
    async with s:
        await s.respond("幫我規劃明天")
    assert llm.requests[0]["effort"] == "high"
    assert tts.spoken[0] == "我想一下。"
    # Fast answer -> no filler
    s, llm, tts = make_session({"reply": "好的。"}, output={"filler": "我想一下。", "filler_after_ms": 200})
    async with s:
        await s.respond("你好")
    assert llm.requests[0]["effort"] == "low"
    assert "我想一下。" not in tts.spoken


async def test_interrupt_keeps_history_append_only():
    s, llm, _ = make_session({"reply": "這是一段很長很長的回答，會被打斷。", "delay": 0.01})
    async with s:
        await s.respond("第一句", speak=False)
        first_turn = list(s.history)

        task = asyncio.create_task(s.respond("第二句", speak=False))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        assert s.history[:2] == first_turn            # earlier history is unchanged
        assert s.history[2]["content"] == "第二句"
        assert "interrupted by the user" in s.history[3]["content"]


async def test_memory_trim():
    s, _, _ = make_session(memory_turns=2)
    async with s:
        for i in range(4):
            await s.respond(f"第{i}句", speak=False)
    users = [m["content"] for m in s.history if m["role"] == "user"]
    assert users == ["第2句", "第3句"]


def test_only_llm_key_needed_for_chat(tmp_path, monkeypatch):
    """An agent can be created with only the LLM key; missing ASR/TTS keys are reported on first use."""
    from loqux.config import ConfigError

    for k in ("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    a = VoiceAgent(prompt="hi", env_file=None)
    assert a.llm is not None
    with pytest.raises(ConfigError, match="ELEVENLABS_API_KEY"):
        a.asr.validate()
    with pytest.raises(ConfigError, match="ELEVENLABS_API_KEY"):
        a.tts.validate()

    # Same when creating provider objects directly: checked on first use
    from loqux import ElevenLabsASR
    b = VoiceAgent(asr=ElevenLabsASR(language="zh"), env_file=None)
    with pytest.raises(ConfigError, match="ELEVENLABS_API_KEY"):
        b.asr.validate()


def test_from_config_matches_constructor(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_REPLY", "from env")
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        "prompt: |\n  You are a robot.\n"
        "mode: voice_only\n"
        "asr: fake\n"
        "llm:\n  provider: fake\n  reply: ${MY_REPLY}\n"
        "tts: fake\n"
        "turn_detection:\n  silence_ms: 500\n",
        encoding="utf-8",
    )
    a = VoiceAgent.from_config(cfg_file, mode="voice_control", llm={"delay": 0.1}, memory_turns=5)
    assert a.config.prompt.strip() == "You are a robot."
    assert a.config.mode == "voice_control"
    assert a.config.memory_turns == 5
    assert a.config.turn_detection.silence_ms == 500
    assert (a.llm.reply, a.llm.delay) == ("from env", 0.1)          # a nested override changes only the given values


def test_from_config_rejects_unknown_keys(tmp_path):
    from loqux.config import ConfigError

    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("llm: fake\npromt: typo\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="promt"):
        VoiceAgent.from_config(cfg_file)


def test_bad_setting_value_is_reported():
    from loqux.config import ConfigError

    with pytest.raises(ConfigError, match="mode"):
        VoiceAgent(llm=FakeLLM(), mode="dance", env_file=None)


# --- prompt ----------------------------------------------------------------
def test_prompt_is_user_text_then_fixed_rules():
    from loqux.prompt import CONTROL_RULES, VISION_RULES, VOICE_RULES

    s, _, _ = make_session(prompt="你是小白。", mode="voice_control")
    assert s.system_prompt == "\n\n".join(["你是小白。", VOICE_RULES, CONTROL_RULES])
    s2, _, _ = make_session()
    assert s2.system_prompt == VOICE_RULES
    s2._camera_on = True                           # the vision rules are added only while the camera is on
    assert s2.system_prompt == "\n\n".join([VOICE_RULES, VISION_RULES])
    for rules in (VOICE_RULES, VISION_RULES, CONTROL_RULES):   # the built-in rules do not specify a reply language
        assert "Chinese" not in rules and "English" not in rules and "中文" not in rules


async def test_context_is_appended_each_turn():
    s, llm, _ = make_session({"reply": "好。"})
    battery = iter([80, 79])

    @s.context
    def state():
        return f"電量 {next(battery)}%"

    async with s:
        await s.respond("你好", speak=False)
        await s.respond("還好嗎", speak=False)
        roles = [m["role"] for m in s.history]
        assert roles == ["user", "system", "assistant", "user", "system", "assistant"]
        assert s.history[1]["content"] == "電量 80%" and s.history[4]["content"] == "電量 79%"
        # When the second turn is sent, the first turn (including its context) is unchanged
        assert llm.requests[1]["history"][:3] == s.history[:3]


async def test_context_kept_when_interrupted():
    s, _, _ = make_session({"reply": "很長的回答會被打斷喔。", "delay": 0.01})
    s.context(lambda: "電量 50%")
    async with s:
        task = asyncio.create_task(s.respond("說話", speak=False))
        await asyncio.sleep(0.03)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert [m["role"] for m in s.history] == ["user", "system", "assistant"]
        assert "interrupted by the user" in s.history[2]["content"]


async def test_custom_filter_runs_after_builtins():
    s, _, tts = make_session({"reply": "**Loqux** 來了😀。"})

    @s.filter
    def pronounce(text: str) -> str:
        return text.replace("Loqux", "洛酷斯")

    async with s:
        await s.respond("hi")
        assert tts.spoken == ["洛酷斯 來了。"]


def test_unknown_settings_are_rejected():
    from loqux.config import ConfigError

    with pytest.raises(TypeError):
        VoiceAgent(llm=FakeLLM(), chunking={"min_chars": 3}, env_file=None)
    with pytest.raises(ConfigError, match="filer"):       # a typo inside a settings group
        VoiceAgent(llm=FakeLLM(), output={"filer": "typo"}, env_file=None)


def test_chunker_never_splits_words():
    def run(*parts):
        c = SentenceChunker(ChunkConfig())
        out = [p for part in parts for p in c.feed(part)]
        return out + ([c.flush()] if c.buf.strip() else [])

    english = "I will move forward about one meter and then turn left toward the kitchen door and wait there for you okay"
    pieces = run(*[w + " " for w in english.split()])
    assert " ".join(pieces).split() == english.split()          # words intact, order unchanged
    assert len(pieces) > 1

    thai = "สวัสดีครับวันนี้อากาศดีมากเราไปเดินเล่นกันที่สวนสาธารณะดีไหมครับ"
    assert run(thai) == [thai]                                     # no safe cut point, so no cut

    assert run("Hello, how are you? I am fine.") == ["Hello, how are you?", "I am fine."]


async def test_metrics_for_typed_turn():
    s, _, _ = make_session({"reply": "好的。", "delay": 0.05})
    got = []
    s.on_metrics(got.append)
    async with s:
        await s.respond("你好")
        m = got[0]
        assert m.llm_ms is not None and m.llm_ms >= 20
        assert m.tts_ms is not None and m.total_ms >= m.llm_ms
        assert m.endpoint_ms is None and m.asr_ms is None   # no voice stages when typing
        assert "LLM" in m.summary()


async def test_metrics_for_voice_turn(monkeypatch):
    s, _, _ = make_session({"reply": "收到。"})
    s.asr = FakeASR(text="幫我開燈")
    got = []
    s.on_metrics(got.append)
    await run_script(monkeypatch, s, [s.open] + SPEECH * 25 + SILENCE * 50)
    m = got[0]
    assert m.endpoint_ms > 0   # the simulated microphone runs faster than real time; only check it was measured
    assert None not in (m.asr_ms, m.llm_ms, m.tts_ms, m.total_ms)
    assert m.total_ms >= m.endpoint_ms


class RefusingLLM(FakeLLM):
    async def respond(self, history, **kw):
        from loqux.types import Done
        yield Done("refusal", {"role": "assistant", "content": []})


async def test_refusal_is_silent_by_default():
    s, _, tts = make_session()
    s.llm = RefusingLLM()
    async with s:
        assert await s.respond("壞問題") == ""
        assert tts.spoken == []
        assert s.history[-1]["content"] == "[declined to answer]"


async def test_refusal_event_can_reply():
    s, _, tts = make_session()
    s.llm = RefusingLLM()
    asked = []

    @s.refusal
    def refuse(text):
        asked.append(text)
        return "抱歉，這個我沒辦法幫忙。"

    async with s:
        assert await s.respond("壞問題") == "抱歉，這個我沒辦法幫忙。"
        assert asked == ["壞問題"]
        assert "".join(tts.spoken) == "抱歉，這個我沒辦法幫忙。"
        assert s.history[-1]["content"] == "抱歉，這個我沒辦法幫忙。"


# --- entrance: open / close --------------------------------------------------
SPEECH, SILENCE = [b"S" * 640], [b"\x00" * 640]


async def run_script(monkeypatch, s, script, tail=0.3):
    import loqux.agent as mod

    class FakeVAD:
        def __init__(self, *a, **k): ...
        def is_speech(self, f): return f[:1] == b"S"

    monkeypatch.setattr(mod, "VAD", FakeVAD)
    s.peripherals = ScriptAudio(script, tail)
    await s.run_async()


def users(s):
    return [m["content"] for m in s.history if m["role"] == "user"]


async def test_nothing_happens_until_open(monkeypatch):
    s, _, _ = make_session({"reply": "收到。"})
    s.asr = FakeASR(text="幫我開燈")
    await run_script(monkeypatch, s, SPEECH * 25 + SILENCE * 50)
    assert s.history == []


async def test_open_listens_one_utterance_then_closes(monkeypatch):
    s, _, tts = make_session({"reply": "收到。"})
    s.asr = FakeASR(text="幫我開燈")
    await run_script(monkeypatch, s, [s.open] + SPEECH * 25 + SILENCE * 50 + SPEECH * 25 + SILENCE * 50)
    assert users(s) == ["幫我開燈"]           # the entrance closed itself before the second utterance
    assert tts.spoken == ["收到。"]
    assert not s.is_open


async def test_open_before_speech_waits_for_speech(monkeypatch):
    """After the button is pressed but before the user speaks: silence alone does not end the utterance."""
    s, _, _ = make_session({"reply": "收到。"})
    s.asr = FakeASR(text="開燈")
    await run_script(monkeypatch, s, [s.open] + SILENCE * 100 + SPEECH * 25 + SILENCE * 50)
    assert users(s) == ["開燈"]


async def test_preroll_covers_late_open(monkeypatch):
    """When open() is called slightly late, audio from just before is still sent to ASR."""
    s, _, _ = make_session()
    sent = []

    class RecordingASR(FakeASR):
        async def stream(self, audio):
            async def tap():
                async for f in audio:
                    sent.append(f)
                    yield f
            async for t in super().stream(tap()):
                yield t

    s.asr = RecordingASR(text="開燈")
    first = b"S" + b"1" * 639
    await run_script(monkeypatch, s, [first] + SPEECH * 4 + [s.open] + SPEECH * 20 + SILENCE * 50)
    assert sent[0] == first


async def test_keep_open_allows_multiple_turns_and_ignores_own_voice(monkeypatch):
    s, _, _ = make_session({"reply": "這是一段比較長的回答。", "delay": 0.03})
    texts = iter(["第一句", "第二句", "第三句"])

    class SeqASR(FakeASR):
        def stream(self, audio):
            self.text = next(texts)
            return super().stream(audio)

    s.asr = SeqASR()
    script = ([lambda: s.open(keep_open=True)] + SPEECH * 25 + SILENCE * 50
              + [until(lambda: s.speaking)] + SPEECH * 10    # sound while the agent speaks (echo): ignored
              + [until(lambda: not s.speaking)] + SPEECH * 25 + SILENCE * 50
              + [until(lambda: len(users(s)) == 2 and not s.speaking)])
    states = []
    await run_script(monkeypatch, s, script + [lambda: states.append(s.is_open)], tail=0.6)
    assert users(s) == ["第一句", "第二句"]
    assert "interrupted" not in str(s.history)
    assert states == [True]                       # the entrance is still open after two turns
    assert not s.is_open                          # closed after run ends


async def test_close_submits_or_discards(monkeypatch):
    s, _, _ = make_session({"reply": "好。"})
    s.asr = FakeASR(text="講到一半")
    await run_script(monkeypatch, s, [s.open] + SPEECH * 25 + [s.close] + SPEECH * 10 + SILENCE * 10)
    assert users(s) == ["講到一半"]           # submitted right away even mid-speech

    s, _, _ = make_session({"reply": "好。"})
    s.asr = FakeASR(text="按錯了")
    await run_script(monkeypatch, s, [s.open] + SPEECH * 25
                     + [lambda: s.close(discard=True)] + SPEECH * 10 + SILENCE * 50)
    assert s.history == []


async def test_open_from_another_thread(monkeypatch):
    import threading

    s, _, _ = make_session({"reply": "好。"})
    s.asr = FakeASR(text="按鈕")
    script = [lambda: threading.Thread(target=s.open).start()] + SILENCE * 5 + SPEECH * 25 + SILENCE * 50
    await run_script(monkeypatch, s, script)
    assert users(s) == ["按鈕"]


async def test_run_without_audio_is_text_only():
    import threading

    s, _, tts = make_session({"reply": "好。"})
    s.peripherals = None
    with pytest.raises(RuntimeError, match="not running"):   # cannot be used before starting
        await s.respond("你好")

    async def chat():
        await asyncio.sleep(0.05)
        assert await s.respond("你好") == "好。"
        threading.Timer(0.05, s.stop).start()

    await asyncio.wait_for(asyncio.gather(s.run_async(), chat()), 5)
    assert tts.spoken == []                              # no audio, no speech


async def test_startup_warms_up_every_connection():
    s, llm, _ = make_session()
    warmed = []
    for name in ("llm", "asr", "tts"):
        p = getattr(s, name)
        p.warmup = (lambda n: (lambda: _record(warmed, n)))(name)
    async with s:
        assert sorted(warmed) == ["asr", "llm", "tts"]
    s.peripherals = None
    warmed.clear()
    async with s:
        assert warmed == ["llm"]                         # text only: only the LLM is connected


async def _record(log, name):
    log.append(name)


# --- audio layer ------------------------------------------------------------
async def test_frames_gives_each_reader_its_own_copy():
    audio = ScriptAudio([b"a" * 1000, b"b" * 280], tail=0)
    got = {1: [], 2: []}

    async def read(k):
        async for f in audio.frames():
            got[k].append(f)

    await asyncio.gather(read(1), read(2))
    assert got[1] == got[2] == [b"a" * 640, b"a" * 360 + b"b" * 280]   # re-framed into 640-byte frames


def test_resampler_streams_the_same_as_one_shot():
    from array import array

    from loqux.audio import Resampler

    pcm = array("h", [(i * 37) % 2000 - 1000 for i in range(4800)]).tobytes()   # 0.1 s at 48 kHz
    whole = Resampler(48000, 16000)(pcm)
    r = Resampler(48000, 16000)
    parts = b"".join(r(pcm[i:i + 963]) for i in range(0, len(pcm), 963))      # deliberately odd chunk sizes
    assert parts == whole
    assert abs(len(whole) // 2 - 1600) <= 1
    assert Resampler(16000, 16000)(pcm) == pcm


# --- interrupt --------------------------------------------------------------
async def test_interrupted_history_keeps_only_what_was_heard():
    """The LLM produces the whole answer at once, but the user interrupts after the first sentence: history keeps only that sentence."""
    s, _, tts = make_session({"reply": "第一句話。第二句話很長很長很長。第三句。"})
    s.peripherals.speaker.play_speed = 0.2          # FakeTTS: 50 ms per character; sentence 1 is 250 ms, sentence 2 is 550 ms
    s._speech_rate = 16               # 4 characters ~ 250 ms
    async with s:
        task = asyncio.create_task(s.respond("說三句話"))
        await asyncio.sleep(0.1)          # sentence 1 played, sentence 2 half played
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert s.history[-1]["content"] == "第一句話。... [interrupted by the user]"


async def test_filler_is_not_recorded_as_heard():
    s, _, _ = make_session({"reply": "好的，我查到了。明天會下雨，記得帶傘。", "delay": 0.02},
                           output={"filler": "我想一下。", "filler_after_ms": 10})
    s.peripherals.speaker.play_speed = 0.2
    s._speech_rate = 16
    async with s:
        task = asyncio.create_task(s.respond("明天天氣"))
        await asyncio.sleep(0.4)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        content = s.history[-1]["content"]
        assert "我想一下" not in content and content.startswith("好的")


def test_heard_text_joins_languages():
    from loqux.agent import _Playback

    pb = _Playback()
    pb.pieces = [("Hello there.", 4, False), ("How are you?", 6, False), ("你好。", 2, False)]
    pb.played_ms = 10_000
    assert pb.heard(4.0) == "Hello there. How are you?你好。"
    pb.played_ms = 900                 # sentence 1 is 1000 ms; 250 ms tolerance
    assert pb.heard(4.0) == "Hello there."
    pb.played_ms = 0
    assert pb.heard(4.0) == ""


def test_speech_rate_learns_from_finished_playback():
    from loqux.agent import _Playback

    s, _, _ = make_session()
    pb = _Playback()
    pb.pieces, pb.played_ms = [("一二三四五六七八九十", 10, False)], 1000   # 10 characters per second
    s._learn_speech_rate(pb)
    assert 4.0 < s._speech_rate < 10.0


async def test_interrupt_from_another_thread(monkeypatch):
    import threading

    s, _, _ = make_session({"reply": "這是一段很長很長的回答，會被打斷。"})
    s.asr = FakeASR(text="說個故事")

    def interrupt_soon():
        threading.Timer(0.15, s.interrupt).start()

    audio_script = [s.open] + SPEECH * 25 + SILENCE * 45 + [interrupt_soon]
    import loqux.agent as mod

    class FakeVAD:
        def __init__(self, *a, **k): ...
        def is_speech(self, f): return f[:1] == b"S"

    monkeypatch.setattr(mod, "VAD", FakeVAD)
    s.peripherals = ScriptAudio(audio_script, tail=0.8, play_speed=0.5)
    await s.run_async()
    assert "interrupted by the user" in s.history[-1]["content"]
    assert not s.speaking


def test_emergency_stop_is_gone():
    s, _, _ = make_session()
    assert not hasattr(s, "emergency_stop") and not hasattr(s, "on_emergency_stop")


# --- respond: text in place of one utterance ---------------------------------
async def test_respond_can_be_interrupted_and_returns_heard_text():
    s, _, _ = make_session({"reply": "第一句話。第二句話很長很長很長。第三句。"})
    s.peripherals.speaker.play_speed = 0.2
    s._speech_rate = 16
    async with s:
        task = asyncio.create_task(s.respond("說三句話"))
        await asyncio.sleep(0.02)
        assert s.speaking
        await asyncio.sleep(0.08)
        s.interrupt()
        assert await task == "第一句話。"                       # no exception; returns what was heard
        assert not s.speaking
        assert s.history[-1]["content"] == "第一句話。... [interrupted by the user]"


async def test_new_text_interrupts_current_answer():
    s, _, _ = make_session({"reply": "這是一段很長很長的回答。", "delay": 0.03})
    async with s:
        first = asyncio.create_task(s.respond("第一個問題", speak=False))
        await asyncio.sleep(0.2)
        second = await s.respond("第二個問題", speak=False)
        assert second == "這是一段很長很長的回答。"
        assert (await first).startswith("這是")                # the first was interrupted; returns what was produced
        assert users(s) == ["第一個問題", "第二個問題"]
        assert "interrupted by the user" in s.history[1]["content"]


async def test_respond_during_voice_run_speaks_and_keeps_listening(monkeypatch):
    s, _, tts = make_session({"reply": "收到。"})
    s.asr = FakeASR(text="語音的問題")

    def typed():
        asyncio.ensure_future(s.respond("打字的問題"))

    states = []
    script = ([lambda: s.open(keep_open=True), typed] + SILENCE * 30 + SPEECH * 25 + SILENCE * 50
              + [lambda: states.append(s.is_open)])
    await run_script(monkeypatch, s, script)
    assert users(s) == ["打字的問題", "語音的問題"]
    assert tts.spoken == ["收到。", "收到。"]
    assert states == [True]


# --- stop --------------------------------------------------------------------
async def test_stop_ends_run_and_frame_readers(monkeypatch):
    import threading

    s, _, _ = make_session()
    import loqux.agent as mod

    class FakeVAD:
        def __init__(self, *a, **k): ...
        def is_speech(self, f): return False

    monkeypatch.setattr(mod, "VAD", FakeVAD)
    s.peripherals = ScriptAudio(SILENCE * 5, tail=30)      # the audio source never ends by itself
    s.open(keep_open=True)
    read = []

    async def my_trigger():                          # the user's own loop reading audio
        async for f in s.peripherals.frames():
            read.append(f)

    threading.Timer(0.2, s.stop).start()             # called from another thread
    await asyncio.wait_for(asyncio.gather(s.run_async(), my_trigger()), 5)
    assert read and not s.is_open and not s.speaking
    s.stop()                                         # calling it while not running is harmless


async def test_respond_errors_use_the_same_handling_as_voice(monkeypatch):
    import loqux.agent as mod
    from loqux import ServiceError

    monkeypatch.setattr(mod, "NETWORK_CHECK_S", 0.05)

    class DownLLM(FakeLLM):
        down = True

        async def respond(self, history, **kw):
            if self.down:
                raise ConnectionRefusedError()
            async for ev in super().respond(history, **kw):
                yield ev

    s, _, _ = make_session()
    s.llm = DownLLM(reply="好。")
    errors, events = [], []
    s.on_error(errors.append)
    s.on_connection(events.append)
    async with s:
        with pytest.raises(ServiceError):
            await s.respond("你好", speak=False)
        assert errors[0].kind == "network" and errors[0].component == "llm"
        assert events == [False] and not s.online

        s.llm.down = False
        await asyncio.sleep(0.2)                         # the network is checked periodically in the background
        assert s.online and events == [False, True]
        assert await s.respond("你好", speak=False) == "好。"


async def test_audio_devices_open_at_startup():
    s, _, _ = make_session()
    opened = []

    async def open_speaker(rate):
        opened.append(rate)

    s.peripherals.speaker.open = open_speaker
    async with s:
        assert opened == [16000] and s.peripherals._pump   # speaker and microphone are open before anything is said

    class BrokenSpeaker(FakeSpeaker):
        def open(self, rate):   # a plain def works too
            raise RuntimeError("speaker not found")

    s.peripherals = Peripherals(microphone=ScriptMic([], 0.3), speaker=BrokenSpeaker(), camera=None)
    with pytest.raises(RuntimeError, match="speaker not found"):   # reported at startup
        async with s:
            pass
    assert not s._running


# --- MCP -----------------------------------------------------------------------
async def test_mcp_servers_are_passed_and_on_mcp_fires():
    from loqux import McpServer

    s, llm, _ = make_session({"reply": "明天會下雨。"},
                             mcp=[McpServer("weather", url="https://example.com/mcp", token="t")])
    calls = []
    s.on_mcp(calls.append)
    async with s:
        await s.respond("明天天氣", speak=False)
    assert [m.name for m in llm.requests[0]["mcp"]] == ["weather"]
    assert (calls[0].server, calls[0].tool, calls[0].args) == ("weather", "lookup", {"q": "明天天氣"})


def test_mcp_from_config_file(tmp_path, monkeypatch):
    monkeypatch.setenv("WEATHER_TOKEN", "secret")
    f = tmp_path / "config.yaml"
    f.write_text("llm: fake\nmcp:\n  - name: weather\n    url: https://example.com/mcp\n"
                 "    token: ${WEATHER_TOKEN}\n", encoding="utf-8")
    a = VoiceAgent.from_config(f)
    assert (a.mcp[0].name, a.mcp[0].token) == ("weather", "secret")


async def test_mcp_needs_a_supporting_llm():
    from loqux.config import ConfigError

    class PlainLLM(FakeLLM):
        supports_mcp = False

    s, _, _ = make_session(mcp=[{"name": "x", "url": "https://example.com"}])
    s.llm = PlainLLM()
    with pytest.raises(ConfigError, match="does not support MCP"):
        async with s:
            pass


def test_anthropic_request_includes_mcp_connector():
    from loqux import AnthropicLLM, McpServer
    from loqux.providers.anthropic import MCP_BETA

    llm = AnthropicLLM(api_key="sk-test")
    req = llm._request([], "sys", [], "low", [McpServer("weather", url="https://e.com/mcp", token="t"),
                                              McpServer("search", url="https://s.com/mcp")])
    assert MCP_BETA in req["betas"]
    assert req["mcp_servers"] == [
        {"type": "url", "url": "https://e.com/mcp", "name": "weather", "authorization_token": "t"},
        {"type": "url", "url": "https://s.com/mcp", "name": "search"},
    ]
    assert {"type": "mcp_toolset", "mcp_server_name": "search"} in req["tools"]
    assert MCP_BETA not in llm._request([], "sys", [], "low")["betas"]   # no MCP, no beta


# --- vision ----------------------------------------------------------------------
class NumberedCamera:
    """A test camera that returns numbered pictures."""

    def __init__(self):
        self.shots = 0

    async def capture(self):
        self.shots += 1
        return b"jpeg%d" % self.shots


def CameraAudio():
    return ScriptAudio(camera=NumberedCamera())


def _pictures(history):
    return [m["images"][0].data for m in history if m.get("images")]


async def test_picture_is_sent_with_each_utterance():
    from loqux import Image
    s, llm, _ = make_session()
    s.peripherals = CameraAudio()
    seen = []
    s.on_picture(lambda pic: seen.append(pic))
    async with s:
        assert s.camera_on
        await s.respond("what is this?", speak=False)
    sent = llm.requests[0]["history"][-1]
    assert sent["content"] == "what is this?" and sent["images"] == [Image(b"jpeg1")]
    assert [p.data for p in seen] == [b"jpeg1"]


async def test_no_camera_sends_no_pictures():
    s, llm, _ = make_session()
    s.peripherals = ScriptAudio(camera=None)
    async with s:
        assert not s.camera_on
        await s.respond("hi", speak=False)
    assert "images" not in llm.requests[0]["history"][-1]


async def test_llm_that_cannot_see_gets_no_pictures():
    s, llm, _ = make_session()
    llm.supports_vision = False
    s.peripherals = cam = CameraAudio()
    async with s:
        assert not s.camera_on
        await s.respond("hi", speak=False)
    assert cam.camera.shots == 0 and "images" not in llm.requests[0]["history"][-1]


async def test_only_the_newest_pictures_are_kept():
    s, llm, _ = make_session()
    s.peripherals = CameraAudio()
    async with s:
        for i in range(4):
            await s.respond(f"turn {i}", speak=False)
    assert _pictures(s.history) == [b"jpeg3", b"jpeg4"]
    removed = [m["content"] for m in s.history if m["role"] == "user" and "[earlier picture removed]" in str(m["content"])]
    assert removed == ["[earlier picture removed] turn 0", "[earlier picture removed] turn 1"]


async def test_no_default_camera_continues_without_vision(caplog):
    s, llm, _ = make_session()
    s.peripherals = ScriptAudio(camera=__import__("loqux.peripherals", fromlist=["DEFAULT"]).DEFAULT)   # not chosen
    async with s:
        assert not s.camera_on
        assert await s.respond("hi", speak=False) == "OK."
    assert "continuing without vision" in caplog.text


async def test_chosen_camera_that_cannot_open_fails_at_startup():
    s, _, _ = make_session()
    s.peripherals = ScriptAudio(camera=3)
    with pytest.raises(RuntimeError, match="camera|OpenCV"):
        async with s:
            pass
    assert not s._running


async def test_command_can_return_a_picture():
    from loqux import Image
    s, llm, _ = make_session({"tool": "snap"}, mode="voice_control")
    s.peripherals = None

    @s.command(blocking=True)
    def snap() -> Image:
        """Take a close-up picture."""
        return ["Close-up:", Image(b"png", "image/png")]

    async with s:
        await s.respond("look closer", speak=False)
    result = llm.requests[1]["history"][-1]["content"][0]
    assert result["content"] == ["Close-up:", Image(b"png", "image/png")]


async def test_command_picture_is_replaced_when_the_llm_cannot_see():
    from loqux import Image
    s, llm, _ = make_session({"tool": "snap"}, mode="voice_control")
    llm.supports_vision = False
    s.peripherals = None

    @s.command(blocking=True)
    def snap():
        """Take a close-up picture."""
        return Image(b"png", "image/png")

    async with s:
        await s.respond("look closer", speak=False)
    assert llm.requests[1]["history"][-1]["content"][0]["content"] == ["[picture not sent: the language model cannot see pictures]"]


def test_image_from_file(tmp_path):
    from loqux import Image
    f = tmp_path / "shot.PNG"
    f.write_bytes(b"\x89PNG")
    assert Image.from_file(f) == Image(b"\x89PNG", "image/png")
    with pytest.raises(ValueError):
        Image.from_file(tmp_path / "shot.bmp")


def test_anthropic_image_messages():
    from loqux import AnthropicLLM, Image
    from loqux.types import ToolResult
    llm = AnthropicLLM(api_key="test")
    m = llm.user_message("what is this?", [Image(b"abc")])
    assert m["content"][0] == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "YWJj"}}
    assert m["content"][1] == {"type": "text", "text": "what is this?"}
    t = llm.tool_results_message([ToolResult("t1", ["Close-up:", Image(b"abc")])])
    assert t["content"][0]["content"][0] == {"type": "text", "text": "Close-up:"}
    assert llm.image_count(m) == 1 and llm.image_count(t) == 1
    stripped = llm.without_images(t, "[removed]")
    assert stripped["content"][0]["content"][1] == {"type": "text", "text": "[removed]"} and llm.image_count(stripped) == 0
    assert llm.user_message("hi") == {"role": "user", "content": "hi"}


# --- command line ------------------------------------------------------------------
def test_cli_device_options():
    import argparse

    from loqux.cli import _peripherals
    p = _peripherals(argparse.Namespace(microphone="2", speaker="USB", camera=None))
    assert (p.microphone.device, p.speaker.device, p.camera.device) == (2, "USB", 0)   # camera 0 = the default
    assert _peripherals(argparse.Namespace(microphone=None, speaker=None, camera="none")).camera is None
    assert _peripherals(argparse.Namespace(microphone=None, speaker=None, camera="/dev/video2")).camera.device == "/dev/video2"


def test_cli_devices_lists_everything(monkeypatch, capsys):
    from loqux import cli
    monkeypatch.setattr(cli.Peripherals, "list", staticmethod(lambda: {
        "microphones": [{"index": 1, "name": "USB Mic", "default_samplerate": 48000}],
        "speakers": [],
        "cameras": [{"index": 0, "width": 1280, "height": 720}],
    }))
    cli.main(["devices"])
    out = capsys.readouterr().out
    assert "USB Mic" in out and "(none found)" in out and "1280x720" in out


async def test_sync_command_runs_off_the_event_loop():
    """A slow plain-def command must not freeze the event loop (listening and speaking)."""
    import threading
    import time as _time

    from loqux.commands import CommandRegistry
    from loqux.types import ToolCall

    reg = CommandRegistry()
    seen = {}

    @reg.command(blocking=True)
    def slow() -> str:
        seen["thread"] = threading.current_thread() is threading.main_thread()
        _time.sleep(0.3)
        return "done"

    ticks = 0

    async def ticker():
        nonlocal ticks
        while True:
            await asyncio.sleep(0.02)
            ticks += 1

    t = asyncio.create_task(ticker())
    result = await reg.execute(ToolCall("1", "slow", {}))
    t.cancel()
    assert result.content == "done" and seen["thread"] is False
    assert ticks >= 5   # the loop kept running while the command slept


async def test_agent_starts_online_after_a_run_that_ended_offline():
    s, _, _ = make_session()
    s.peripherals = None
    s.online = False
    async with s:
        assert s.online


async def test_push_microphone_accepts_audio_from_another_thread():
    import threading

    from loqux import PushMicrophone
    mic = PushMicrophone()
    p = Peripherals(microphone=mic, speaker=FakeSpeaker(), camera=None)
    got = []

    async def read():
        async for f in p.frames():
            got.append(f)

    await p.open(16000)
    reader = asyncio.create_task(read())
    await asyncio.sleep(0.01)
    t = threading.Thread(target=lambda: (mic.push(b"\x01" * 1000), mic.push(b"\x02" * 280), mic.end()))
    t.start()
    t.join()
    await asyncio.wait_for(reader, 2)
    assert got == [b"\x01" * 640, b"\x01" * 360 + b"\x02" * 280]   # re-framed into 640-byte frames
    await p.close()


async def test_devices_can_be_mixed_and_written_with_plain_def():
    from loqux import Camera, Microphone, Speaker

    class SyncCamera:   # no base class, plain def
        def capture(self):
            return b"jpeg"

    p = Peripherals(microphone="USB", camera=SyncCamera())
    assert isinstance(p.microphone, Microphone) and p.microphone.device == "USB"
    assert isinstance(p.speaker, Speaker) and p.speaker.device is None
    await p.open_camera()
    assert p.has_camera and await p.capture() == b"jpeg"
    assert isinstance(Peripherals(camera=2).camera, Camera) and Peripherals(camera=None).camera is None


async def test_interrupt_clears_the_speaker_buffer():
    s, _, _ = make_session({"reply": "第一句話。第二句話很長很長很長。第三句。"})
    s.peripherals.speaker.play_speed = 0.2
    cleared = []
    s.peripherals.speaker.clear = lambda: cleared.append(True)   # a plain def is fine
    async with s:
        task = asyncio.create_task(s.respond("說三句話"))
        await asyncio.sleep(0.1)
        s.interrupt()
        await task
    assert cleared == [True]


def test_camera_list_stops_guessing_after_two_misses(monkeypatch):
    import types

    import loqux.peripherals as mod

    tried = []

    class Cap:
        def __init__(self, i):
            tried.append(i)
            self.i = i

        def isOpened(self):
            return self.i in (0, 1)

        def get(self, prop):
            return 640

        def release(self):
            pass

    cv2 = types.SimpleNamespace(VideoCapture=Cap, CAP_PROP_FRAME_WIDTH=3, CAP_PROP_FRAME_HEIGHT=4)
    monkeypatch.setattr(mod, "_cv2", lambda: cv2)
    monkeypatch.setattr(mod, "_sd", lambda: types.SimpleNamespace(query_devices=lambda: []))
    monkeypatch.setattr(mod.glob, "glob", lambda pattern: [])   # no /dev/video*: numbers are guessed
    found = mod.Peripherals.list()["cameras"]
    assert [c["index"] for c in found] == [0, 1] and tried == [0, 1, 2, 3]
    monkeypatch.setattr(mod.glob, "glob", lambda pattern: ["/dev/video0", "/dev/video5"])
    tried.clear()
    mod.Peripherals.list()
    assert tried == [0, 5]                                     # Linux: only the devices that exist


async def test_cli_enter_stops_an_answer_or_toggles_listening():
    from loqux.cli import _on_enter

    s, _, _ = make_session({"reply": "這是一段很長很長的回答。", "delay": 0.05})
    async with s:
        s.open(keep_open=True)
        answer = asyncio.create_task(s.respond("你好"))
        await asyncio.sleep(0.2)
        assert _on_enter(s) == "Stopped. Listening..."
        await answer
        assert not s.speaking and s.is_open                    # the answer stopped, listening stays on
        assert "interrupted by the user" in s.history[-1]["content"]
        assert _on_enter(s) == "Paused. Press Enter to resume."


def test_audio_service_not_running_is_explained(monkeypatch, tmp_path):
    import sys

    from loqux import cli

    (tmp_path / "sounddevice.py").write_text("raise Exception('Error initializing PortAudio')")
    monkeypatch.syspath_prepend(tmp_path)
    monkeypatch.delitem(sys.modules, "sounddevice", raising=False)
    with pytest.raises(SystemExit, match="audio service"):
        cli.main(["devices"])


def test_banner_only_where_it_can_be_shown(monkeypatch):
    import io
    import os

    from loqux import __version__, banner

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    def shown(out, columns=80):
        monkeypatch.setattr(banner.shutil, "get_terminal_size", lambda: os.terminal_size((columns, 24)))
        banner.show_banner(out)
        return out.getvalue()

    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    colored = shown(Terminal())
    assert f"Loqux {__version__}" in colored and "\033[38;" in colored
    assert "m" + banner._SLOGAN in colored      # the slogan is in color too
    assert colored.isascii()                    # so no console encoding can fail on it
    monkeypatch.setenv("NO_COLOR", "1")
    assert "\033" not in shown(Terminal())
    assert shown(Terminal(), columns=40) == ""  # too narrow: the lines would wrap
    assert shown(io.StringIO()) == ""           # piped into a file or another program
