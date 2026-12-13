"""Turn domain events into an AG-UI stream (https://docs.ag-ui.com) over server-sent events."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import asdict
from typing import Any

from ag_ui import core
from ag_ui.encoder import EventEncoder

from ..domain import events
from ..domain.errors import DomainError

log = logging.getLogger(__name__)

CUSTOM = {
    events.AgentStarted: 'agent_start',
    events.ToolCalled: 'tool_call',
    events.ToolReturned: 'tool_result',
    events.AgentFinished: 'agent_end',
    events.AgentFailed: 'agent_error',
    events.UsageReported: 'usage',
    events.Notice: 'notice',
}


class Translator:
    """Each visible agent run becomes one assistant message, opened when it first writes."""

    def __init__(self) -> None:
        self.open: set[str] = set()

    def translate(self, event: events.Event) -> list[core.BaseEvent]:
        if isinstance(event, events.TextDelta):
            if not event.visible:
                return [core.CustomEvent(name='internal_text', value=asdict(event))]
            out: list[core.BaseEvent] = []
            if event.invocation not in self.open:
                self.open.add(event.invocation)
                out.append(core.TextMessageStartEvent(message_id=event.invocation, role='assistant', name=event.agent))
            return [*out, core.TextMessageContentEvent(message_id=event.invocation, delta=event.text)]
        out = [core.CustomEvent(name=CUSTOM[type(event)], value=asdict(event))]
        if isinstance(event, events.AgentFinished | events.AgentFailed) and event.invocation in self.open:
            self.open.remove(event.invocation)
            out.insert(0, core.TextMessageEndEvent(message_id=event.invocation))
        return out


async def stream(thread_id: str, run_id: str, work: Callable[[events.Emit], Awaitable[Any]]) -> AsyncIterator[str]:
    """Run `work` and stream what it emits. Closing the stream cancels the work."""
    queue: asyncio.Queue[core.BaseEvent | None] = asyncio.Queue()
    translator = Translator()

    def emit(event: events.Event) -> None:
        for translated in translator.translate(event):
            queue.put_nowait(translated)

    async def produce() -> None:
        try:
            await work(emit)
            final: core.BaseEvent = core.RunFinishedEvent(thread_id=thread_id, run_id=run_id)
        except DomainError as error:
            final = core.RunErrorEvent(message=str(error))
        except Exception as error:
            log.exception('Run failed')
            final = core.RunErrorEvent(message=str(error))
        for message_id in translator.open:  # AG-UI forbids finishing with a message open.
            queue.put_nowait(core.TextMessageEndEvent(message_id=message_id))
        queue.put_nowait(final)
        queue.put_nowait(None)

    encoder = EventEncoder()
    task = asyncio.create_task(produce())
    try:
        yield encoder.encode(core.RunStartedEvent(thread_id=thread_id, run_id=run_id))
        while (event := await queue.get()) is not None:
            yield encoder.encode(event)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)  # Let it save what it has.
