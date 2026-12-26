"""Commands: Python functions registered with a decorator, called by the LLM through tool calling."""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError, create_model

from .types import Command, Image, ToolCall, ToolResult

log = logging.getLogger(__name__)

CommandHandler = Callable[[Command], Any]


@dataclass
class CommandSpec:
    name: str
    description: str
    model: type[BaseModel]
    func: Callable[..., Any]
    blocking: bool

    def tool_definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": _clean_schema(self.model.model_json_schema()),
        }


def _clean_schema(schema: dict) -> dict:
    """Remove pydantic title/default and add additionalProperties: false (required by strict mode)."""
    if isinstance(schema, dict):
        schema = {k: _clean_schema(v) for k, v in schema.items() if k not in ("title", "default")}
        if schema.get("type") == "object":
            schema.setdefault("additionalProperties", False)
            schema.setdefault("properties", {})
            schema.setdefault("required", [])
    elif isinstance(schema, list):
        schema = [_clean_schema(v) for v in schema]
    return schema


def _model_from_signature(name: str, func: Callable) -> type[BaseModel]:
    fields: dict[str, Any] = {}
    for p in inspect.signature(func).parameters.values():
        if p.annotation is inspect.Parameter.empty:
            raise TypeError(f"Command {name}: parameter {p.name} needs a type annotation")
        default = ... if p.default is inspect.Parameter.empty else p.default
        fields[p.name] = (p.annotation, default)
    return create_model(f"{name}_args", **fields)


class CommandRegistry:
    def __init__(self):
        self.specs: dict[str, CommandSpec] = {}
        self.handlers: list[CommandHandler] = []
        self._background: set[asyncio.Task] = set()
        self.vision = True    # whether the LLM can see images returned by commands

    def command(
        self,
        func: Callable | None = None,
        *,
        name: str | None = None,
        description: str | None = None,
        blocking: bool = False,
    ):
        """Register a command. The function's parameter types are the command schema; the docstring is the description the LLM sees.

        blocking=False: reply "ok" to the LLM as soon as the command is dispatched, without waiting for it to finish.
        blocking=True: wait for the return value; the LLM sees the result (e.g. a sensor reading).
            Return an Image, or a list of text and Images, to show the LLM a picture.
        """
        def wrap(f: Callable) -> Callable:
            n = name or f.__name__
            self.specs[n] = CommandSpec(
                name=n,
                description=(description or inspect.getdoc(f) or n).strip(),
                model=_model_from_signature(n, f),
                func=f,
                blocking=blocking,
            )
            return f
        return wrap(func) if func else wrap

    def on_command(self, handler: CommandHandler) -> CommandHandler:
        """Called for every command that runs, with Command(name, args, raw)."""
        self.handlers.append(handler)
        return handler

    def tool_definitions(self) -> list[dict]:
        return [s.tool_definition() for s in self.specs.values()]

    async def _run(self, spec: CommandSpec, cmd: Command) -> Any:
        result = None
        for h in self.handlers:
            r = h(cmd)
            if inspect.isawaitable(r):
                await r
        if inspect.iscoroutinefunction(spec.func):
            return await spec.func(**cmd.args)
        # a plain def runs in a worker thread, so a slow command does not freeze listening or speaking
        result = await asyncio.to_thread(spec.func, **cmd.args)
        return await result if inspect.isawaitable(result) else result

    async def execute(self, call: ToolCall) -> ToolResult:
        spec = self.specs.get(call.name)
        if spec is None:
            return ToolResult(call.id, f"Unknown command: {call.name}", is_error=True)
        try:
            args = spec.model.model_validate(call.args).model_dump()
        except ValidationError as e:
            return ToolResult(call.id, f"Invalid arguments: {e.errors(include_url=False)}", is_error=True)

        cmd = Command(name=spec.name, args=args, raw=json.dumps({"name": spec.name, "args": args}, ensure_ascii=False))
        if not spec.blocking:
            task = asyncio.create_task(self._run(spec, cmd))
            self._background.add(task)
            task.add_done_callback(self._done)
            return ToolResult(call.id, "ok")
        try:
            result = await self._run(spec, cmd)
        except Exception as e:  # tell the LLM the command failed instead of breaking the conversation
            log.exception("Command %s failed", spec.name)
            return ToolResult(call.id, f"Command failed: {e}", is_error=True)
        return ToolResult(call.id, "ok" if result is None else self._to_content(result))

    def _to_content(self, value: Any) -> str | list:
        """Turn a return value into what the LLM sees: text, or a list of text and images."""
        if isinstance(value, Image):
            value = [value]
        if isinstance(value, (list, tuple)) and any(isinstance(v, Image) for v in value):
            parts: list = []
            for v in value:
                if isinstance(v, Image):
                    parts.append(v if self.vision else "[picture not sent: the language model cannot see pictures]")
                else:
                    parts.append(_to_text(v))
            return parts
        return _to_text(value)

    def _done(self, task: asyncio.Task) -> None:
        self._background.discard(task)
        if not task.cancelled() and task.exception():
            log.error("Background command failed", exc_info=task.exception())


def _to_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except TypeError:
        return str(value)
