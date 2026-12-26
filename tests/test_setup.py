"""loqux setup: no real API keys needed; network requests use fake responses."""
import stat
import sys

import pytest

from loqux import setup as S


def test_write_env_keeps_other_lines(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# my settings\nOTHER=1\nELEVENLABS_API_KEY=old\n", encoding="utf-8")
    S.write_env(env, {"ELEVENLABS_API_KEY": "new", "ELEVENLABS_VOICE_ID": "v1"})
    assert env.read_text(encoding="utf-8") == "# my settings\nOTHER=1\nELEVENLABS_API_KEY=new\nELEVENLABS_VOICE_ID=v1\n"
    if sys.platform != "win32":   # Windows has no such permission bits
        assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert S.read_env(env)["ELEVENLABS_VOICE_ID"] == "v1"


def test_gitignore_warning(tmp_path):
    env = tmp_path / ".env"
    assert S.gitignore_warning(env) is None                # no .gitignore, no warning
    (tmp_path / ".gitignore").write_text("build/\n")
    assert ".env" in S.gitignore_warning(env)
    (tmp_path / ".gitignore").write_text("build/\n.env\n")
    assert S.gitignore_warning(env) is None


def _client(handler):
    """A fake http_get: handler returns (status, JSON) or raises."""
    return lambda url, headers: handler(url)


def test_check_elevenlabs_responses():
    voices = {"voices": [{"voice_id": "a", "name": "Amy", "labels": {"accent": "american"}}]}
    ok = S.check_elevenlabs("k", _client(lambda r: (200, voices)))
    assert ok.ok and ok.voices[0]["voice_id"] == "a"
    assert S.describe_voice(ok.voices[0]) == "Amy (american)"
    assert not S.check_elevenlabs("k", _client(lambda r: (401, None))).ok
    missing = {"detail": {"status": "missing_permissions", "message": "missing voices_read"}}
    perm = S.check_elevenlabs("k", _client(lambda r: (401, missing)))
    assert perm.ok and "voices_read" in perm.message and perm.voices == []
    assert S.check_voice("k", "a", _client(lambda r: (401, missing))).ok
    assert not S.check_elevenlabs("k", _client(lambda r: (401, {"detail": {"status": "invalid_api_key"}}))).ok
    limited = S.check_elevenlabs("k", _client(lambda r: (403, None)))
    assert limited.ok and "permission" in limited.message               # a restricted key is still valid

    def boom(r):
        raise S.NetworkError("no network")
    assert "network" in S.check_elevenlabs("k", _client(boom)).message


def test_check_voice():
    assert S.check_voice("k", "a", _client(lambda r: (200, {"name": "Amy"}))).message == "voice: Amy"
    assert not S.check_voice("k", "zzz", _client(lambda r: (404, None))).ok


@pytest.fixture
def fake_checks(monkeypatch):
    voices = [{"voice_id": f"id{i}", "name": f"Voice{i}"} for i in range(1, 4)]
    monkeypatch.setattr(S, "check_anthropic", lambda key, model=None: S.Check(key == "sk-good", "claude"))
    monkeypatch.setattr(S, "check_elevenlabs", lambda key, get=None: S.Check(key == "el-good", "el", voices))
    monkeypatch.setattr(S, "check_voice", lambda key, vid, get=None: S.Check(vid.startswith("id"), "voice"))
    for k in S.KEYS:
        monkeypatch.delenv(k, raising=False)


def _answers(*items):
    it = iter(items)
    return lambda prompt="": next(it)


def test_setup_flow_retries_and_picks_voice(tmp_path, fake_checks):
    env = tmp_path / ".env"
    out = []
    S.run_setup(
        env,
        ask=_answers("", "2"),                                   # reject the bad Claude key; pick voice 2
        ask_secret=_answers("sk-bad", "sk-good", "el-good"),
        out=out.append,
    )
    assert S.read_env(env) == {"ANTHROPIC_API_KEY": "sk-good", "ELEVENLABS_API_KEY": "el-good",
                               "ELEVENLABS_VOICE_ID": "id2"}
    assert any("loqux run" in line for line in out)


def test_setup_enter_keeps_existing(tmp_path, fake_checks):
    env = tmp_path / ".env"
    S.write_env(env, {"ANTHROPIC_API_KEY": "sk-good", "ELEVENLABS_API_KEY": "el-good",
                      "ELEVENLABS_VOICE_ID": "id1"})
    S.run_setup(env, ask=_answers(""), ask_secret=_answers("", ""), out=lambda s: None)
    assert S.read_env(env)["ELEVENLABS_VOICE_ID"] == "id1"
    assert S.read_env(env)["ANTHROPIC_API_KEY"] == "sk-good"


def test_check_mode(tmp_path, fake_checks, monkeypatch):
    env = tmp_path / ".env"
    S.write_env(env, {"ANTHROPIC_API_KEY": "sk-good", "ELEVENLABS_API_KEY": "el-good",
                      "ELEVENLABS_VOICE_ID": "id1"})
    lines = []
    assert S.run_check(env, out=lines.append)
    assert sum("✓" in line for line in lines) == 3
    monkeypatch.setenv("ELEVENLABS_API_KEY", "el-bad")                  # environment variables win
    assert not S.run_check(env, out=lambda s: None)
    monkeypatch.delenv("ELEVENLABS_API_KEY")
    S.write_env(env, {"ELEVENLABS_VOICE_ID": ""})
    lines.clear()
    assert not S.run_check(env, out=lines.append)
    assert any("ELEVENLABS_VOICE_ID" in line for line in lines)


def test_cli_setup_check_exit_code(tmp_path, fake_checks, monkeypatch):
    from loqux.cli import main

    env = tmp_path / ".env"
    S.write_env(env, {"ANTHROPIC_API_KEY": "sk-bad"})
    with pytest.raises(SystemExit) as e:
        main(["setup", "--check", "--env", str(env)])
    assert e.value.code == 1
