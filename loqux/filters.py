"""Text processing before TTS. The two built-in filters always run; add your own with @agent.filter."""
from __future__ import annotations

import re

_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\uFE0F\u200D]+"
)
_MD = re.compile(r"(\*\*|__|`|^#+\s*|^\s*[-*]\s+|^\s*\d+\.\s+)", re.MULTILINE)


def strip_emoji(text: str) -> str:
    return _EMOJI.sub("", text)


def strip_markdown(text: str) -> str:
    return _MD.sub("", text)


BUILTIN_FILTERS = [strip_markdown, strip_emoji]
