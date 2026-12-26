"""Audio helpers: the frame format, sample rate conversion, and voice activity detection."""
from __future__ import annotations

from array import array

import webrtcvad

SAMPLE_RATE = 16000                        # format of frames(): 16 kHz, 16-bit, mono
FRAME_MS = 20
FRAME_BYTES = SAMPLE_RATE * 2 * FRAME_MS // 1000


class Resampler:
    """Convert 16-bit mono PCM from one sample rate to another (linear interpolation). Can be fed chunk by chunk."""

    def __init__(self, src: int, dst: int):
        self.src, self.dst = src, dst
        self.step = src / dst
        self.pos = 0.0
        self.last: int | None = None
        self.carry = b""

    def __call__(self, pcm: bytes) -> bytes:
        if self.src == self.dst:
            return pcm
        data = self.carry + pcm
        cut = len(data) - len(data) % 2
        self.carry = data[cut:]
        samples = array("h")
        samples.frombytes(data[:cut])
        buf = ([self.last] if self.last is not None else []) + samples.tolist()
        if len(buf) < 2:
            return b""
        out = array("h")
        pos, last_index = self.pos, len(buf) - 1
        while pos < last_index:
            i = int(pos)
            a = buf[i]
            out.append(int(a + (buf[i + 1] - a) * (pos - i)))
            pos += self.step
        self.pos = pos - last_index
        self.last = buf[-1]
        return out.tobytes()


class VAD:
    """Internal: whether a frame contains speech (used to measure silence, not as a trigger)."""

    def __init__(self, aggressiveness: int = 2):
        self.vad = webrtcvad.Vad(aggressiveness)

    def is_speech(self, frame: bytes) -> bool:
        return self.vad.is_speech(frame, SAMPLE_RATE)
