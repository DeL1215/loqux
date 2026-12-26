"""Providers: create the object yourself, or let VoiceAgent create it from a name (string or dict).

To add a provider: implement an interface from base.py and add it to _REGISTRY below.
"""
from __future__ import annotations

import importlib
from typing import Any

from ..config import ConfigError
from .base import ASRProvider, LLMProvider, TTSProvider

_REGISTRY = {
    "asr": {"elevenlabs": "elevenlabs_asr:ElevenLabsASR"},
    "llm": {"anthropic": "anthropic:AnthropicLLM"},
    "tts": {"elevenlabs": "elevenlabs_tts:ElevenLabsTTS"},
}
_BASES = {"asr": ASRProvider, "llm": LLMProvider, "tts": TTSProvider}


def create_provider(kind: str, spec: Any):
    """spec can be a provider object, a name ("elevenlabs"), or a dict ({"provider": "elevenlabs", ...})."""
    if isinstance(spec, _BASES[kind]):
        return spec
    if isinstance(spec, str):
        name, options = spec, {}
    elif isinstance(spec, dict):
        options = dict(spec)
        name = options.pop("provider", None)
    else:
        raise ConfigError(f"Invalid {kind} setting: {spec!r}")
    if name not in _REGISTRY[kind]:
        raise ConfigError(f"Unknown {kind} provider: {name} (available: {', '.join(_REGISTRY[kind])})")
    module, cls_name = _REGISTRY[kind][name].split(":")
    cls = getattr(importlib.import_module(f".{module}", __name__), cls_name)
    try:
        return cls(**options)
    except TypeError as e:
        raise ConfigError(f"Invalid arguments for {kind} ({name}): {e}") from e
