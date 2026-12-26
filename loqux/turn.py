"""Decide whether the user has finished speaking.

1. The ASR says the turn ended (end_of_turn, e.g. ElevenLabs turn prediction) and the audio has also been quiet briefly -> done
2. The ASR gives no signal, but silence exceeds silence_ms -> done (fallback)

To use your own logic, subclass TurnDetector, override is_done, and pass it as VoiceAgent(turn_detector=...).
"""
from __future__ import annotations

from .config import TurnConfig

MIN_SILENCE_MS = 150      # even when the ASR says the turn ended, require this much local silence (guards against early calls)


class TurnDetector:
    def __init__(self, cfg: TurnConfig | None = None):
        self.cfg = cfg or TurnConfig()

    def is_done(self, text: str, silence_ms: int, asr_end_of_turn: bool = False) -> bool:
        if silence_ms < MIN_SILENCE_MS:
            return False
        if asr_end_of_turn and text.strip():
            return True
        return silence_ms >= self.cfg.silence_ms
