"""Records the tool calls an agent makes during one run.

The RunHooks callbacks of the installed openai-agents version provide neither
the arguments nor a call ID, and cannot tell parallel calls of the same tool
apart. Wrapping on_invoke_tool gives both, and marks the actual start and end.
"""
import dataclasses
import json
import time
from contextvars import ContextVar
from typing import Any, Awaitable, Callable
from uuid import uuid4

from agents import FunctionTool
from agents.tool import default_tool_error_function

from vector_backend.storage.redaction import redact_tool_args

_current_call: ContextVar[dict | None] = ContextVar("current_tool_call", default=None)


# The argument of a tool that the chat may show while the tool runs.
_SHOWN_ARGUMENT = {"document_search": "query"}
_SHOWN_LENGTH = 120


def _shown_query(name: str, args: dict[str, Any]) -> str | None:
    """Helper: short description of what a tool is working on, or None."""
    value = redact_tool_args(name, args).get(_SHOWN_ARGUMENT.get(name))
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text if len(text) <= _SHOWN_LENGTH else text[:_SHOWN_LENGTH].rstrip() + "…"


def _parse_args(raw: str) -> dict[str, Any]:
    """Helper: turn the model's JSON arguments into a dict. Returns {} for invalid JSON."""
    try:
        args = json.loads(raw) if raw else {}
    except ValueError:
        return {}                     # the SDK rejects the call itself
    return args if isinstance(args, dict) else {"value": args}


class ToolCallTracker:
    """Pass as the run context. *notify* receives an event as each call starts and ends."""

    def __init__(self, notify: Callable[[dict], Awaitable[None]]):
        """Start with no recorded calls.

        Args:
            notify: Called with an event dict when a tool starts, completes, or fails.
        """
        self.calls: list[dict] = []   # in the order the calls started
        self._notify = notify

    async def run(self, name: str, raw_args: str, invoke: Callable[[], Awaitable[Any]]) -> Any:
        """Run one tool call, record it in .calls, and report its start and end.

        Args:
            name: Name of the tool.
            raw_args: The model's arguments, as a JSON string.
            invoke: Executes the tool.

        Returns:
            The tool's own result. Exceptions are reported and passed on.
        """
        call = {"id": str(uuid4()), "name": name, "args": _parse_args(raw_args),
                "duration_ms": None}
        event = {"name": name, "tool_call_id": call["id"]}
        query = _shown_query(name, call["args"])
        await self._notify({"type": "tool_running", **event, **({"query": query} if query else {})})

        self.calls.append(call)
        state = {"failed": False}
        token = _current_call.set(state)
        start = time.perf_counter()
        try:
            return await invoke()
        except Exception:
            state["failed"] = True
            raise
        finally:
            call["duration_ms"] = round((time.perf_counter() - start) * 1000)
            _current_call.reset(token)
            if state["failed"]:
                await self._notify({"type": "tool_error", **event,
                                    "error": "Tool execution failed"})
            else:
                await self._notify({"type": "tool_complete", **event})


def report_tool_failure(ctx, error: Exception) -> str:
    """failure_error_function for tools.

    The SDK turns tool exceptions into a normal result for the model, so this
    is the only place where a failure is visible. The model still receives the
    SDK's default message.
    """
    state = _current_call.get()
    if state is not None:
        state["failed"] = True
    return default_tool_error_function(ctx, error)


def tracked(tool: FunctionTool) -> FunctionTool:
    """Return a copy of *tool* that reports to the run's ToolCallTracker, if there is one."""
    async def on_invoke_tool(ctx, raw_args: str) -> Any:
        """Helper: run the original tool, through the tracker when the run has one."""
        if not isinstance(ctx.context, ToolCallTracker):
            return await tool.on_invoke_tool(ctx, raw_args)
        return await ctx.context.run(
            tool.name, raw_args, lambda: tool.on_invoke_tool(ctx, raw_args))

    return dataclasses.replace(tool, on_invoke_tool=on_invoke_tool)
