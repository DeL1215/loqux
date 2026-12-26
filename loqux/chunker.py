"""Split text streamed from the LLM into pieces suitable for TTS.

Length is measured in "units" so it works across languages:
- CJK characters: 1 unit each (a character is roughly part of a word)
- Other languages: 2 units per word (an English word is about as long as two Chinese characters)

Cuts are made only at punctuation, whitespace, or between CJK characters, never in the middle of a word.
For languages without spaces between words (such as Thai), text accumulates until punctuation or the end if there is no safe cut.
"""
from __future__ import annotations

import re
import unicodedata

from .config import ChunkConfig

HARD = set("。！？；!?;\n")
SOFT = set("，、：,:")
_ASCII_END = re.compile(r"[.!?](?=\s)")   # . ! ? only end a sentence when followed by whitespace (not 3.5 or e.g.)
_WORD = re.compile(r"[^\s]+")


def is_cjk(ch: str) -> bool:
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return False
    return name.startswith(("CJK UNIFIED", "CJK COMPATIBILITY IDEOGRAPH", "HIRAGANA", "KATAKANA", "HANGUL"))


def text_units(text: str) -> int:
    units = 0
    for word in _WORD.findall(text):
        cjk = sum(1 for ch in word if is_cjk(ch))
        rest = len(word) - cjk
        units += cjk + (2 if rest and any(ch.isalnum() and not is_cjk(ch) for ch in word) else 0)
    return units


class SentenceChunker:
    def __init__(self, cfg: ChunkConfig):
        self.cfg = cfg
        self.buf = ""
        self.first = True

    def _cut(self, i: int) -> str:
        piece, self.buf = self.buf[: i + 1], self.buf[i + 1 :]
        self.first = False
        return piece.strip()

    def _boundary(self, i: int, first: bool) -> bool:
        ch = self.buf[i]
        if ch in HARD or (first and ch in SOFT):
            return True
        return ch in ".!?" and bool(_ASCII_END.match(self.buf, i))

    def _safe_cut(self) -> int | None:
        """Find a cut point when the text is too long: within the limit, prefer soft punctuation, then whitespace, then between CJK characters."""
        best: dict[int, int] = {}          # priority -> last cut point within the limit
        for i in range(1, len(self.buf) - 1):
            ch = self.buf[i]
            if ch in SOFT:
                rank = 0
            elif ch.isspace():
                rank = 1
            elif is_cjk(ch) and is_cjk(self.buf[i + 1]):
                rank = 2
            else:
                continue
            units = text_units(self.buf[: i + 1])
            if units > self.cfg.max_chars:
                break
            if units >= self.cfg.min_chars:
                best[rank] = i
        return best[min(best)] if best else None

    def _find_cut(self) -> int | None:
        min_units = self.cfg.first_chunk_min_chars if self.first else self.cfg.min_chars
        for i in range(len(self.buf)):
            if self._boundary(i, self.first) and text_units(self.buf[: i + 1]) >= min_units:
                return i
        if text_units(self.buf) >= self.cfg.max_chars:
            return self._safe_cut()
        return None

    def feed(self, text: str) -> list[str]:
        self.buf += text
        out = []
        while (i := self._find_cut()) is not None:
            piece = self._cut(i)
            if piece:
                out.append(piece)
        return out

    def flush(self) -> str | None:
        piece, self.buf = self.buf.strip(), ""
        return piece or None
