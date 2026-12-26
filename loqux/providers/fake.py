"""Fake providers: no API key or network needed. For tests and development."""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from ..types import Done, Image, McpCall, TextDelta, ToolCall, ToolResult, Transcript
from .base import ASRProvider, LLMProvider, TTSProvider


class FakeASR(ASRProvider):
    """Ignores the audio content: gives an interim result on the first audio and a final result at the end."""

    def __init__(self, *, text: str = "hello"):
        self.text = text

    async def stream(self, audio: AsyncIterator[bytes]) -> AsyncIterator[Transcript]:
        text, first = self.text, True
        async for _ in audio:
            if first:
                first = False
                yield Transcript(text, False)
        yield Transcript(text, True)


class FakeTTS(TTSProvider):
    """Produces 50 ms of silence per character."""

    def __init__(self):
        self.spoken: list[str] = []

    async def stream(self, text: AsyncIterator[str]) -> AsyncIterator[bytes]:
        async for piece in text:
            self.spoken.append(piece)
            yield b"\x00\x00" * (800 * len(piece))


class FakeLLM(LLMProvider):
    """Replies with fixed text; with tool set, calls that tool in the first round; with MCP servers, first calls mcp_tool on the first server."""
    supports_mcp = True
    supports_vision = True

    def __init__(self, *, reply: str = "OK.", delay: float = 0.0,
                 tool: str | None = None, tool_args: dict[str, Any] | None = None,
                 mcp_tool: str = "lookup"):
        self.reply, self.delay, self.tool, self.tool_args = reply, delay, tool, tool_args or {}
        self.mcp_tool = mcp_tool
        self.requests: list[dict] = []

    def user_message(self, text, images=()):
        m = {"role": "user", "content": text}
        if images:
            m["images"] = list(images)
        return m
    def assistant_text_message(self, text): return {"role": "assistant", "content": text}
    def context_message(self, text): return {"role": "system", "content": text}
    def tool_results_message(self, results: list[ToolResult]):
        return {"role": "user", "content": [dict(r.__dict__) for r in results]}

    def image_count(self, message):
        n = len(message.get("images", []))
        if isinstance(message.get("content"), list):
            for r in message["content"]:
                if isinstance(r, dict) and isinstance(r.get("content"), list):
                    n += sum(1 for c in r["content"] if isinstance(c, Image))
        return n

    def without_images(self, message, note):
        m = dict(message)
        if m.pop("images", None):
            m["content"] = f"{note} {m['content']}"
        if isinstance(m.get("content"), list):
            m["content"] = [
                {**r, "content": [note if isinstance(c, Image) else c for c in r["content"]]}
                if isinstance(r, dict) and isinstance(r.get("content"), list) else r
                for r in m["content"]
            ]
        return m

    async def respond(self, history, *, system, tools, effort, mcp=()):
        self.requests.append({"history": list(history), "effort": effort, "tools": tools, "mcp": list(mcp)})
        if mcp:
            yield McpCall(mcp[0].name, self.mcp_tool, {"q": history[-1]["content"]})
        after_tool = isinstance(history[-1]["content"], list)
        for ch in self.reply:
            if self.delay:
                await asyncio.sleep(self.delay)
            yield TextDelta(ch)
        if self.tool and not after_tool and any(t["name"] == self.tool for t in tools):
            yield ToolCall("call_1", self.tool, self.tool_args)
            yield Done("tool_use", {"role": "assistant", "content": self.reply + json.dumps(self.tool_args)})
        else:
            yield Done("end_turn", {"role": "assistant", "content": self.reply})
