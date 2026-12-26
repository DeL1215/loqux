"""Settings, and loading them from YAML.

Every setting can be passed directly to VoiceAgent; YAML is just another way to write them, with the same key names.
Each settings group accepts a settings object (e.g. TurnConfig(silence_ms=500)) or a dict.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel as _BaseModel
from pydantic import ConfigDict

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class ConfigError(ValueError):
    pass


class BaseModel(_BaseModel):
    """Base of all settings groups: misspelled or unknown keys raise an error instead of being silently ignored."""
    model_config = ConfigDict(extra="forbid")


class McpServer(BaseModel):
    """A remote MCP server. With Claude, the server is called by Claude in the cloud, so its URL must be reachable from the internet.

    token: the auth token (sent along with requests to the LLM provider, which calls the server on your behalf).
    """
    name: str
    url: str
    token: str | None = None

    def __init__(self, name: str | None = None, /, **data: Any):
        if name is not None:
            data["name"] = name
        super().__init__(**data)


class TurnConfig(BaseModel):
    """End-of-turn detection: mainly the ASR's end-of-turn signal; without one, silence_ms of silence ends the turn."""
    silence_ms: int = 800


class ChunkConfig(BaseModel):
    """Internal: how LLM text is split into sentences for TTS."""
    first_chunk_min_chars: int = 4
    min_chars: int = 8
    max_chars: int = 40


class OutputConfig(BaseModel):
    filler: str | None = None          # said first when the answer is slow, e.g. "Let me think."; None = say nothing
    filler_after_ms: int = 1500        # how long to wait for an answer before saying the filler


class Settings(BaseModel):
    """All VoiceAgent settings other than providers."""
    prompt: str = ""
    mode: Literal["voice_only", "voice_control"] = "voice_only"
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    turn_detection: TurnConfig = TurnConfig()
    output: OutputConfig = OutputConfig()
    memory_turns: int = 20
    max_tool_rounds: int = 8


def _substitute_env(value: Any) -> Any:
    """Replace ${VAR} in YAML with environment variables; unset ones become None."""
    if isinstance(value, str):
        whole = _ENV_PATTERN.fullmatch(value)
        if whole:
            return os.environ.get(whole.group(1)) or None

        def repl(m: re.Match) -> str:
            name = m.group(1)
            if not os.environ.get(name):
                raise ConfigError(f"Environment variable {name} is not set")
            return os.environ[name]
        return _ENV_PATTERN.sub(repl, value)
    if isinstance(value, dict):
        return {k: _substitute_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute_env(v) for v in value]
    return value


def deep_merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for k, v in extra.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_env(env_file: str | Path | None) -> None:
    """Load .env (existing environment variables are not overwritten)."""
    if env_file and Path(env_file).is_file():
        load_dotenv(env_file, override=False)


def read_yaml(path: str | Path) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except FileNotFoundError as e:
        raise ConfigError(f"Config file not found: {path}") from e
    if not isinstance(raw, dict):
        raise ConfigError(f"Invalid config file: {path}")
    return _substitute_env(raw)
