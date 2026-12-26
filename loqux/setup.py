"""loqux setup: enter API keys and pick a voice step by step, save them to .env, and check right away that they work.

  loqux setup            interactive setup
  loqux setup --check    only check the current settings (changes no files); exits with code 1 on problems
"""
from __future__ import annotations

import getpass
import json
import os
import stat
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

ELEVENLABS_API = "https://api.elevenlabs.io/v1"
KEYS = ("ANTHROPIC_API_KEY", "ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID")


@dataclass
class Check:
    ok: bool
    message: str
    voices: list[dict] = field(default_factory=list)


# --- checks -------------------------------------------------------------------
HttpGet = Callable[[str, dict], "tuple[int, Any]"]


class NetworkError(Exception):
    pass


def http_get(url: str, headers: dict) -> tuple[int, Any]:
    """GET a JSON API and return (status code, JSON body or None). Raises NetworkError when unreachable."""
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except ValueError:
            return e.code, None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise NetworkError(str(e)) from e


def check_anthropic(key: str | None, model: str | None = None) -> Check:
    """Check that the key is valid and can use the default model. With no key, use the `ant auth login` credentials."""
    import anthropic

    from .providers.anthropic import DEFAULT_MODEL

    model = model or DEFAULT_MODEL
    try:
        client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()
        client.models.retrieve(model)
    except anthropic.AuthenticationError:
        return Check(False, "invalid API key")
    except anthropic.PermissionDeniedError:
        return Check(False, f"this key has no access to {model}")
    except anthropic.NotFoundError:
        return Check(False, f"model {model} not found; this account may not have access yet")
    except anthropic.APIConnectionError:
        return Check(False, "cannot reach Anthropic; check your network")
    except Exception as e:
        if "authentication" in str(e).lower():   # no key and not logged in
            return Check(False, "ANTHROPIC_API_KEY is not set, and you are not logged in with ant auth login")
        return Check(False, f"{type(e).__name__}: {e}")
    return Check(True, f"can use {model}" + ("" if key else " (using ant auth login credentials)"))


def check_elevenlabs(key: str, get: HttpGet = http_get) -> Check:
    """Check that the key is valid, and fetch the list of available voices."""
    try:
        status, data = get(f"{ELEVENLABS_API}/voices", {"xi-api-key": key})
    except NetworkError:
        return Check(False, "cannot reach ElevenLabs; check your network")
    if _missing_permission(status, data):   # a restricted key: valid, but cannot read the voice list
        return Check(True, "key is valid but lacks the voices_read permission; enter a voice ID directly")
    if status == 401:
        return Check(False, "invalid API key")
    if status != 200:
        return Check(False, f"ElevenLabs returned {status}")
    voices = (data or {}).get("voices", [])
    return Check(True, f"key is valid, {len(voices)} voices available", voices)


def check_voice(key: str, voice_id: str, get: HttpGet = http_get) -> Check:
    try:
        status, data = get(f"{ELEVENLABS_API}/voices/{voice_id}", {"xi-api-key": key})
    except NetworkError:
        return Check(False, "cannot reach ElevenLabs; check your network")
    if status == 200:
        return Check(True, f"voice: {(data or {}).get('name', voice_id)}")
    if _missing_permission(status, data):
        return Check(True, "cannot verify the voice (the key lacks voices_read); using it as entered")
    if status in (400, 404):
        return Check(False, f"voice {voice_id} not found")
    return Check(False, f"ElevenLabs returned {status}")


def _missing_permission(status: int, data: Any) -> bool:
    """For a valid key that lacks a permission, ElevenLabs returns 401 with missing_permissions, or sometimes 403."""
    if status == 403:
        return True
    detail = (data or {}).get("detail") if isinstance(data, dict) else None
    return status == 401 and isinstance(detail, dict) and detail.get("status") == "missing_permissions"


def describe_voice(v: dict) -> str:
    labels = v.get("labels") or {}
    extra = ", ".join(str(labels[k]) for k in ("language", "accent", "gender") if labels.get(k))
    return f"{v.get('name', '?')}" + (f" ({extra})" if extra else "")


# --- .env -------------------------------------------------------------------
def read_env(path: Path) -> dict[str, str]:
    return {k: v for k, v in dotenv_values(path).items() if v} if path.is_file() else {}


def write_env(path: Path, values: dict[str, str]) -> None:
    """Update these keys in .env and leave everything else untouched. On Linux and macOS the file is made readable only by you."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    done = set()
    for i, line in enumerate(lines):
        name = line.split("=", 1)[0].strip().removeprefix("export ").strip()
        if "=" in line and not line.lstrip().startswith("#") and name in values:
            lines[i] = f"{name}={values[name]}"
            done.add(name)
    lines += [f"{k}={v}" for k, v in values.items() if k not in done]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


def gitignore_warning(env_path: Path) -> str | None:
    gi = env_path.parent / ".gitignore"
    if not gi.is_file():
        return None
    names = {line.strip().lstrip("/") for line in gi.read_text(encoding="utf-8").splitlines()}
    if env_path.name not in names and "*.env" not in names and ".env*" not in names:
        return f"Warning: {gi} does not exclude {env_path.name}, so your API keys could be committed. Add a line {env_path.name} to .gitignore"
    return None


# --- flow ---------------------------------------------------------------------
def _mask(value: str | None) -> str:
    if not value:
        return "not set"
    return value[:4] + "..." + value[-4:] if len(value) > 12 else "set"


def _mark(c: Check) -> str:
    return ("✓ " if c.ok else "✗ ") + c.message


def run_check(env_path: Path, out: Callable[[str], None] = print) -> bool:
    """Check the settings in .env and the environment. Environment variables win, as in VoiceAgent."""
    values = {**read_env(env_path), **{k: os.environ[k] for k in KEYS if os.environ.get(k)}}
    out(f"Checking {env_path} (environment variables take precedence)")
    ok = True

    c = check_anthropic(values.get("ANTHROPIC_API_KEY"))
    out(f"  Claude      {_mark(c)}")
    ok &= c.ok

    el = values.get("ELEVENLABS_API_KEY")
    if not el:
        out("  ElevenLabs  ✗ ELEVENLABS_API_KEY is not set (needed for voice)")
        return False
    c = check_elevenlabs(el)
    out(f"  ElevenLabs  {_mark(c)}")
    ok &= c.ok

    voice = values.get("ELEVENLABS_VOICE_ID")
    if not voice:
        out("  Voice       ✗ ELEVENLABS_VOICE_ID is not set (needed for voice)")
        return False
    if c.ok:
        v = check_voice(el, voice)
        out(f"  Voice       {_mark(v)}")
        ok &= v.ok
    return ok


def run_setup(
    env_path: Path,
    ask: Callable[[str], str] = input,
    ask_secret: Callable[[str], str] = getpass.getpass,
    out: Callable[[str], None] = print,
) -> None:
    current = read_env(env_path)
    new: dict[str, str] = {}
    out(f"Settings are saved to {env_path.resolve()}. Press Enter to keep the current value.\n")

    # 1. Claude
    out("1/3 Claude API key (https://console.anthropic.com/)")
    out("    On your own computer you can leave this empty and log in with `ant auth login` instead.")
    while True:
        key = ask_secret(f"    ANTHROPIC_API_KEY [{_mask(current.get('ANTHROPIC_API_KEY'))}]: ").strip()
        key = key or current.get("ANTHROPIC_API_KEY", "")
        c = check_anthropic(key or None)
        out(f"    {_mark(c)}")
        if c.ok or ask("    Use it anyway? (y/N): ").strip().lower() == "y":
            if key:
                new["ANTHROPIC_API_KEY"] = key
            break

    # 2. ElevenLabs
    out("\n2/3 ElevenLabs API key (https://elevenlabs.io/app/settings/api-keys), used for both speech recognition and synthesis")
    voices: list[dict] = []
    while True:
        key = ask_secret(f"    ELEVENLABS_API_KEY [{_mask(current.get('ELEVENLABS_API_KEY'))}]: ").strip()
        key = key or current.get("ELEVENLABS_API_KEY", "")
        if not key:
            out("    Skipped (only loqux chat text testing will work)")
            break
        c = check_elevenlabs(key)
        out(f"    {_mark(c)}")
        if c.ok or ask("    Use this key anyway? (y/N): ").strip().lower() == "y":
            new["ELEVENLABS_API_KEY"] = key
            voices = c.voices
            break

    # 3. Voice
    el_key = new.get("ELEVENLABS_API_KEY")
    if el_key:
        out("\n3/3 Pick a voice")
        shown = voices[:30]
        for i, v in enumerate(shown, 1):
            out(f"    {i:2d}. {describe_voice(v)}")
        if not voices:
            out("    (Voice list unavailable. Copy a voice ID from https://elevenlabs.io/app/voice-lab and paste it here.)")
        if len(voices) > len(shown):
            out(f"    ...and {len(voices) - len(shown)} more; you can paste any voice ID")
        cur = current.get("ELEVENLABS_VOICE_ID")
        while True:
            hint = f"current: {cur}" if cur else "not set"
            ans = ask(f"    Number or voice ID [{hint}]: ").strip()
            if not ans:
                if cur:
                    new["ELEVENLABS_VOICE_ID"] = cur
                break
            if ans.isdigit() and 1 <= int(ans) <= len(shown):
                v = shown[int(ans) - 1]
                new["ELEVENLABS_VOICE_ID"] = v["voice_id"]
                out(f"    ✓ {describe_voice(v)}")
                break
            c = check_voice(el_key, ans)
            out(f"    {_mark(c)}")
            if c.ok:
                new["ELEVENLABS_VOICE_ID"] = ans
                break

    if not new:
        out("\nNothing to save.")
        return
    write_env(env_path, new)
    out(f"\nSaved to {env_path}")
    if warning := gitignore_warning(env_path):
        out(warning)
    missing = [k for k in ("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID") if k not in new]
    out("\nNext:")
    out("  loqux chat     text chat")
    if not missing:
        out("  loqux run      voice conversation")
    else:
        out(f"  Voice conversation also needs: {', '.join(missing)}")
