"""Claude (Anthropic Messages API).

- Streaming text output
- Adaptive thinking with per-turn effort
- Robot commands via tool calling (strict mode)
- Remote MCP runs in the cloud through Claude's MCP connector
- After history is trimmed, old thinking blocks are dropped by the API (drop_block), avoiding a 400
"""
from __future__ import annotations

import base64
from collections.abc import AsyncIterator
from typing import Any

from anthropic import AsyncAnthropic

from ..types import Done, Image, McpCall, TextDelta, ToolCall, ToolResult
from .base import LLMEvent, LLMProvider

MCP_BETA = "mcp-client-2025-11-20"
BINDING_BETA = "thinking-binding-controls-2026-08-01"


DEFAULT_MODEL = "claude-haiku-5-5"


def _image_block(image: Image) -> dict:
    data = base64.standard_b64encode(image.data).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": image.media_type, "data": data}}


def _tool_content(content: Any) -> Any:
    if isinstance(content, str):
        return content
    return [_image_block(c) if isinstance(c, Image) else {"type": "text", "text": str(c)} for c in content]


def _image_slots(message: Any):
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return
    for b in content:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "image":
            yield b
        elif b.get("type") == "tool_result" and isinstance(b.get("content"), list):
            yield from (c for c in b["content"] if isinstance(c, dict) and c.get("type") == "image")


class AnthropicLLM(LLMProvider):
    supports_mcp = True
    supports_vision = True

    """Claude.

    api_key defaults to ANTHROPIC_API_KEY, or the account logged in with `ant auth login`.
    MCP servers are set with VoiceAgent(mcp=[...]) and called in the cloud by Claude's MCP connector.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 4096,
    ):
        self.model = model
        self.max_tokens = max_tokens
        # A voice conversation cannot wait long: 30 s timeout; the SDK retries connection and server errors twice
        opts = {"timeout": 30.0, "max_retries": 2}
        self.client = AsyncAnthropic(api_key=api_key, **opts) if api_key else AsyncAnthropic(**opts)

    async def warmup(self) -> None:
        # Fetch the model info once: opens the connection up front (reused by later requests) and checks the key and model
        await self.client.models.retrieve(self.model)

    # --- history message format ---------------------------------------------
    def user_message(self, text: str, images: list[Image] = ()) -> Any:
        if not images:
            return {"role": "user", "content": text}
        return {"role": "user", "content": [*(_image_block(i) for i in images), {"type": "text", "text": text}]}

    def assistant_text_message(self, text: str) -> Any:
        return {"role": "assistant", "content": [{"type": "text", "text": text}]}

    def context_message(self, text: str) -> Any:
        # mid-conversation system message: placed after the user message, so the cache is not broken
        return {"role": "system", "content": text}

    def tool_results_message(self, results: list[ToolResult]) -> Any:
        return {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": r.id, "content": _tool_content(r.content), "is_error": r.is_error}
                for r in results
            ],
        }

    def image_count(self, message: Any) -> int:
        return sum(1 for _ in _image_slots(message))

    def without_images(self, message: Any, note: str) -> Any:
        if not any(True for _ in _image_slots(message)):
            return message
        def strip(blocks: list) -> list:
            out = []
            for b in blocks:
                if isinstance(b, dict) and b.get("type") == "image":
                    out.append({"type": "text", "text": note})
                elif isinstance(b, dict) and b.get("type") == "tool_result" and isinstance(b.get("content"), list):
                    out.append({**b, "content": strip(b["content"])})
                else:
                    out.append(b)
            return out
        return {**message, "content": strip(message["content"])}

    # --- streaming response -----------------------------------------------------
    def _request(self, history, system, tools, effort, mcp=()) -> dict:
        tool_defs: list[dict] = []
        for t in tools:
            d = {**t, "strict": True}   # arguments always match the schema
            # Command arguments are short, so eager_input_streaming stays off to keep server-side schema validation
            tool_defs.append(d)

        servers = list(mcp)
        betas = [BINDING_BETA]
        req: dict[str, Any] = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=history,
            thinking={"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}},
            output_config={"effort": effort},
        )
        if servers:
            betas.append(MCP_BETA)
            req["mcp_servers"] = [
                {"type": "url", "url": s.url, "name": s.name,
                 **({"authorization_token": s.token} if s.token else {})}
                for s in servers
            ]
            tool_defs += [{"type": "mcp_toolset", "mcp_server_name": s.name} for s in servers]
        if tool_defs:
            req["tools"] = tool_defs
        req["betas"] = betas
        return req

    async def respond(self, history, *, system, tools, effort, mcp=()) -> AsyncIterator[LLMEvent]:
        req = self._request(history, system, tools, effort, mcp)
        async with self.client.beta.messages.stream(**req) as stream:
            async for event in stream:
                if event.type == "text":
                    yield TextDelta(event.text)
                elif event.type == "content_block_stop" and event.content_block.type == "mcp_tool_use":
                    b = event.content_block   # arguments are complete
                    yield McpCall(getattr(b, "server_name", ""), b.name, getattr(b, "input", None))
            msg = await stream.get_final_message()

        # On refusal or max_tokens, tool_use may be incomplete, so it is not executed
        if msg.stop_reason not in ("refusal", "max_tokens"):
            for block in msg.content:
                if block.type == "tool_use":
                    yield ToolCall(block.id, block.name, block.input)
        # content goes back into history unchanged (thinking blocks must not be modified)
        yield Done(msg.stop_reason or "end_turn", {"role": "assistant", "content": msg.content})
