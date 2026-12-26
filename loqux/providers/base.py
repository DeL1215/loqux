"""ASR / LLM / TTS interfaces. A new provider only needs to implement one of these classes.

Audio is always 16-bit mono little-endian PCM.
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

from ..config import ConfigError, McpServer
from ..types import Done, Image, McpCall, TextDelta, ToolCall, ToolResult, Transcript

LLMEvent = TextDelta | ToolCall | McpCall | Done


def require_key(value: str | None, env_var: str, service: str) -> str:
    """Use the argument if given, else the environment variable; raise if neither is set."""
    value = value or os.environ.get(env_var)
    if not value:
        raise ConfigError(f"{service} needs {env_var}: pass it as an argument or set the environment variable")
    return value


class ASRProvider(ABC):
    sample_rate: int = 16000

    def validate(self) -> None:
        """Check settings (e.g. the API key). Called when VoiceAgent starts."""

    async def warmup(self) -> None:
        """Open connections up front to save the handshake on first use. Called when VoiceAgent starts."""

    async def close(self) -> None:
        """Close connections."""

    @abstractmethod
    def stream(self, audio: AsyncIterator[bytes]) -> AsyncIterator[Transcript]:
        """Take the audio stream of one utterance and yield transcripts. Yield the last final result when audio ends.

        Providers with an end-of-turn signal set Transcript.end_of_turn to True when the user has finished.
        """


class TTSProvider(ABC):
    sample_rate: int = 16000

    def validate(self) -> None:
        """Check settings (e.g. the API key). Called when VoiceAgent starts."""

    async def warmup(self) -> None:
        """Open connections up front to save the handshake on first use. Called when VoiceAgent starts."""

    async def close(self) -> None:
        """Close connections."""

    @abstractmethod
    def stream(self, text: AsyncIterator[str]) -> AsyncIterator[bytes]:
        """Take text piece by piece and yield audio chunks."""


class LLMProvider(ABC):
    supports_mcp: bool = False      # whether VoiceAgent(mcp=[...]) can be used
    supports_vision: bool = False   # whether it can look at pictures (camera pictures and images from commands)

    def validate(self) -> None:
        """Check settings. Called when VoiceAgent starts."""

    async def warmup(self) -> None:
        """Open connections up front to save the handshake on the first reply. Called when VoiceAgent starts."""

    @abstractmethod
    def respond(
        self,
        history: list[Any],
        *,
        system: str,
        tools: list[dict],
        effort: str,
        mcp: list[McpServer] = (),
    ) -> AsyncIterator[LLMEvent]:
        """Stream one response. Must yield Done last.

        tools use a generic format: {"name", "description", "input_schema"}.
        mcp lists the MCP servers to enable; yield McpCall when an MCP tool is called.
        """

    @abstractmethod
    def user_message(self, text: str, images: list[Image] = ()) -> Any:
        """What the user said, with the camera picture taken at that moment if there is one."""

    @abstractmethod
    def assistant_text_message(self, text: str) -> Any: ...

    @abstractmethod
    def context_message(self, text: str) -> Any:
        """Per-turn dynamic state (e.g. sensor readings), placed after the user message."""

    @abstractmethod
    def tool_results_message(self, results: list[ToolResult]) -> Any:
        """Command results. A result's content is text, or a list of text and Images."""

    def image_count(self, message: Any) -> int:
        """How many pictures a history message holds. Used to drop old pictures from memory."""
        return 0

    def without_images(self, message: Any, note: str) -> Any:
        """The same message with every picture replaced by the text note."""
        return message
