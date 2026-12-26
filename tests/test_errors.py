"""Error classification and offline handling."""

import anthropic
import httpx2 as httpx_mod
import pytest

from loqux import ServiceError
from loqux.errors import classify
from loqux.providers.fake import FakeASR, FakeLLM
from tests.test_core import SILENCE, SPEECH, make_session, run_script, until, users


def _anthropic_error(cls, status, message="error"):
    req = httpx_mod.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(message, response=httpx_mod.Response(status, request=req), body=None)


def test_classify_anthropic_errors():
    req = httpx_mod.Request("POST", "https://api.anthropic.com/v1/messages")
    assert classify(_anthropic_error(anthropic.AuthenticationError, 401), "llm").kind == "auth"
    assert classify(_anthropic_error(anthropic.RateLimitError, 429), "llm").kind == "rate_limit"
    assert classify(_anthropic_error(anthropic.InternalServerError, 500), "llm").kind == "service"
    low = _anthropic_error(anthropic.BadRequestError, 400, "Your credit balance is too low")
    assert classify(low, "llm").kind == "quota"
    assert classify(anthropic.APIConnectionError(request=req), "llm").kind == "network"


def test_classify_general_errors():
    assert classify(ConnectionRefusedError()).kind == "network"
    assert classify(TimeoutError()).kind == "network"
    assert classify(RuntimeError("weird")).kind == "unknown"
    e = classify(ConnectionRefusedError(), "tts")
    assert e.retryable and "Speech synthesis" in str(e) and "cannot reach" in str(e)
    assert not classify(_anthropic_error(anthropic.AuthenticationError, 401)).retryable


class FlakyLLM(FakeLLM):
    """Raises the given error on the first fail_times calls."""

    def __init__(self, error, fail_times=1, **kw):
        super().__init__(**kw)
        self.error, self.fail_times = error, fail_times

    async def respond(self, history, **kw):
        if self.fail_times > 0:
            self.fail_times -= 1
            raise self.error
        async for ev in super().respond(history, **kw):
            yield ev


async def test_respond_raises_classified_error():
    s, _, _ = make_session()
    s.llm = FlakyLLM(ConnectionResetError())
    async with s:
        with pytest.raises(ServiceError) as e:
            await s.respond("Hello", speak=False)
        assert e.value.kind == "network" and e.value.component == "llm"
        assert "[an error occurred]" in str(s.history[-1])   # the history is still complete
        assert await s.respond("Hello", speak=False) == "OK."


async def test_network_error_goes_offline_and_recovers(monkeypatch):
    import loqux.agent as mod
    monkeypatch.setattr(mod, "NETWORK_CHECK_S", 0.05)
    """LLM network failure -> offline, background checks -> after recovery the conversation continues."""
    s, _, tts = make_session()
    s.llm = FlakyLLM(ConnectionResetError(), reply="Got it.")
    events, errors = [], []
    s.on_connection(events.append)
    s.on_error(errors.append)

    warmups = {"n": 0}

    class ProbeASR(FakeASR):
        async def warmup(self):
            warmups["n"] += 1
            if warmups["n"] < 3:   # 1st at startup; 2nd check still offline; 3rd recovers
                if warmups["n"] > 1:
                    raise ConnectionRefusedError()

    s.asr = ProbeASR(text="Turn on the light")
    frames = (SPEECH * 25 + SILENCE * 50 + [until(lambda: events == [False, True])]
              + SPEECH * 25 + SILENCE * 50 + [until(lambda: len(users(s)) == 2)])
    await run_script(monkeypatch, s, [lambda: s.open(keep_open=True)] + frames, tail=0.5)
    assert errors[0].kind == "network" and errors[0].component == "llm"
    assert events == [False, True]
    assert s.online
    assert len(users(s)) == 2                                     # the second utterance is answered after recovery


async def test_startup_auth_error_stops(monkeypatch):
    s, _, _ = make_session()

    class BadASR(FakeASR):
        async def warmup(self):
            raise ServiceError("auth", "asr", "auth_error")

    s.asr = BadASR()
    with pytest.raises(ServiceError, match="API key"):
        await run_script(monkeypatch, s, SPEECH * 5)


async def test_startup_without_network_waits_offline(monkeypatch):
    import loqux.agent as mod
    monkeypatch.setattr(mod, "NETWORK_CHECK_S", 0.05)
    s, _, _ = make_session()
    events = []
    s.on_connection(events.append)
    n = {"warmups": 0}

    class LateASR(FakeASR):
        async def warmup(self):
            n["warmups"] += 1
            if n["warmups"] == 1:
                raise ConnectionRefusedError()

    s.asr = LateASR(text="Hello")
    await run_script(monkeypatch, s, [s.open, until(lambda: events == [False, True])] + SPEECH * 25 + SILENCE * 50
                     + [until(lambda: users(s))], tail=0.5)
    assert events == [False, True]
    assert users(s) == ["Hello"]
