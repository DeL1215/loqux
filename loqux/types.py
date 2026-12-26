"""Event types passed between modules."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Image:
    """A picture to show the language model: from the camera, or returned by one of your commands.

    data: the encoded image (JPEG, PNG, GIF, or WebP).
    """
    data: bytes
    media_type: str = "image/jpeg"

    @classmethod
    def from_file(cls, path: str | Path) -> Image:
        """Load an image file. The type is taken from the file extension."""
        path = Path(path)
        types = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                 ".gif": "image/gif", ".webp": "image/webp"}
        media_type = types.get(path.suffix.lower())
        if media_type is None:
            raise ValueError(f"Unsupported image type: {path.suffix} (use JPEG, PNG, GIF, or WebP)")
        return cls(path.read_bytes(), media_type)


@dataclass
class Transcript:
    """ASR output. is_final=False is an interim result that may still change.

    end_of_turn: the ASR provider judged that the user finished this utterance (e.g. ElevenLabs turn prediction).
    """
    text: str
    is_final: bool
    end_of_turn: bool = False


@dataclass
class TextDelta:
    """A small piece of text streamed from the LLM."""
    text: str


@dataclass
class ToolCall:
    """A local tool (a command you registered) the LLM asked to run."""
    id: str
    name: str
    args: Any


@dataclass
class McpCall:
    """The LLM called an MCP tool (the argument of on_mcp)."""
    server: str          # the MCP server name (McpServer.name)
    tool: str            # the tool name
    args: Any            # the call arguments


@dataclass
class Done:
    """One LLM response finished. message is in the provider's native format and goes back into history unchanged."""
    stop_reason: str
    message: Any


ToolContent = str | Image


@dataclass
class ToolResult:
    """content: text, or a list of text and images."""
    id: str
    content: str | list[ToolContent]
    is_error: bool = False


@dataclass
class Command:
    """A control command handed to your callback."""
    name: str
    args: dict[str, Any]
    raw: str = ""


@dataclass
class TurnMetrics:
    """Latency of each stage of one turn, in milliseconds. Stages that were not measured are None (e.g. the voice stages in text-only tests).

    endpoint_ms: user's last sound -> end of turn detected
    asr_ms: end of turn detected -> transcript received
    llm_ms: request sent -> first LLM text
    tts_ms: first LLM text -> first audio starts playing
    total_ms: user's last sound (or text sent, when typing) -> first audio starts playing (the wait the user perceives)
    filler: whether a filler was said this turn (if so, the first audio may be the filler)
    """
    endpoint_ms: float | None = None
    asr_ms: float | None = None
    llm_ms: float | None = None
    tts_ms: float | None = None
    total_ms: float | None = None
    filler: bool = False

    def summary(self) -> str:
        names = [("endpoint", self.endpoint_ms), ("ASR", self.asr_ms), ("LLM", self.llm_ms),
                 ("TTS", self.tts_ms), ("total", self.total_ms)]
        parts = [f"{n} {v:.0f}ms" for n, v in names if v is not None]
        return ", ".join(parts) + (" (filler used)" if self.filler else "")
