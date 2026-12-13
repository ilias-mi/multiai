"""Run one agent once, turning what it does into domain events."""

import json
from collections.abc import Callable
from typing import Any

from pydantic_ai import Agent, FunctionToolCallEvent, FunctionToolResultEvent
from pydantic_ai.messages import (
    ModelMessage,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    TextPartDelta,
    ToolReturnPart,
)
from pydantic_ai.usage import UsageLimits

from ..domain import events

MAX_SHOWN = 2_000


async def run_agent(
    agent: Agent[Any, str],
    prompt: str,
    *,
    invocation: str,
    visible: bool,
    emit: events.Emit,
    history: list[ModelMessage] | None = None,
    deps: Any = None,
    max_requests: int = 8,
    stop: Callable[[], bool] = lambda: False,
) -> str:
    """Return the text written. `stop` is asked before each model request after the first, to end a run early."""
    name = agent.name or 'agent'
    text: list[str] = []
    requests = 0
    async with agent.iter(
        prompt, message_history=history, deps=deps, usage_limits=UsageLimits(request_limit=max_requests)
    ) as run:
        try:
            async for node in run:
                if Agent.is_model_request_node(node):
                    if requests and stop():
                        break
                    requests += 1
                    separate = bool(text)  # Text from separate model responses is separate paragraphs.
                    async with node.stream(run.ctx) as stream:
                        async for event in stream:
                            chunk = ''
                            if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                                chunk = event.part.content
                            elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                                chunk = event.delta.content_delta
                            if chunk:
                                if separate:
                                    chunk, separate = '\n\n' + chunk, False
                                text.append(chunk)
                                emit(events.TextDelta(invocation, name, visible, chunk))
                elif Agent.is_call_tools_node(node):
                    async with node.stream(run.ctx) as handle:
                        async for event in handle:
                            if isinstance(event, FunctionToolCallEvent):
                                args = event.part.args_as_json_str()[:MAX_SHOWN]
                                emit(events.ToolCalled(invocation, event.part.tool_call_id, event.part.tool_name, args))
                            elif isinstance(event, FunctionToolResultEvent):
                                emit(_returned(invocation, event))
        finally:  # Also report what a failed or stopped run has used.
            used = run.usage
            tokens = (used.input_tokens, used.output_tokens, used.cache_read_tokens)
            emit(events.UsageReported(invocation, used.requests, *tokens))
    return ''.join(text)


def _returned(invocation: str, event: FunctionToolResultEvent) -> events.ToolReturned:
    part = event.part
    ok = isinstance(part, ToolReturnPart) and part.outcome == 'success'
    content = part.content
    shown = content if isinstance(content, str) else json.dumps(content, default=str)
    return events.ToolReturned(invocation, part.tool_call_id, part.tool_name or '', shown[:MAX_SHOWN], ok)
