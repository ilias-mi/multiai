"""What happens during a run. Transports (AG-UI, logs, tests) consume these.

`invocation` identifies one execution of one agent, since the same agent can run twice in parallel.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AgentStarted:
    invocation: str
    agent: str
    visible: bool  # Whether its text belongs in the chat.
    task: str = ''
    skills: tuple[str, ...] = ()
    tools: tuple[str, ...] = ()


@dataclass(frozen=True)
class TextDelta:
    invocation: str
    agent: str
    visible: bool
    text: str


@dataclass(frozen=True)
class ToolCalled:
    invocation: str
    call_id: str
    tool: str
    args: str


@dataclass(frozen=True)
class ToolReturned:
    invocation: str
    call_id: str
    tool: str
    result: str
    ok: bool


@dataclass(frozen=True)
class AgentFinished:
    invocation: str
    agent: str


@dataclass(frozen=True)
class AgentFailed:
    invocation: str
    agent: str
    message: str


@dataclass(frozen=True)
class UsageReported:
    """What one execution of an agent cost."""

    invocation: str
    llm_calls: int
    input_tokens: int
    output_tokens: int
    cached_tokens: int  # The part of `input_tokens` read from the prompt cache.


@dataclass(frozen=True)
class Notice:
    message: str


Event = AgentStarted | TextDelta | ToolCalled | ToolReturned | AgentFinished | AgentFailed | UsageReported | Notice
Emit = Callable[[Event], Any]
