"""Condense a run's events into what the activity view needs after a reload."""

from typing import Any

from ..domain import events


class Trace:
    def __init__(self) -> None:
        self._runs: dict[str, dict[str, Any]] = {}

    def add(self, event: events.Event) -> None:
        match event:
            case events.AgentStarted():
                self._runs[event.invocation] = {
                    'invocation': event.invocation,
                    'agent': event.agent,
                    'task': event.task,
                    'skills': list(event.skills),
                    'visible': event.visible,
                    'output': '',
                    'calls': [],
                    'status': 'running',
                }
            case events.TextDelta() if not event.visible:
                self._runs[event.invocation]['output'] += event.text
            case events.ToolCalled():
                self._runs[event.invocation]['calls'].append(
                    {'id': event.call_id, 'tool': event.tool, 'args': event.args, 'result': None, 'ok': None}
                )
            case events.ToolReturned():
                for call in self._runs[event.invocation]['calls']:
                    if call['id'] == event.call_id:
                        call.update(result=event.result, ok=event.ok)
            case events.UsageReported():
                self._runs[event.invocation]['usage'] = {
                    'llm_calls': event.llm_calls,
                    'input_tokens': event.input_tokens,
                    'output_tokens': event.output_tokens,
                    'cached_tokens': event.cached_tokens,
                }
            case events.AgentFinished():
                self._runs[event.invocation]['status'] = 'done'
            case events.AgentFailed():
                self._runs[event.invocation].update(status='failed', error=event.message)

    def entries(self) -> list[dict[str, Any]]:
        return [{**r, 'status': 'stopped'} if r['status'] == 'running' else r for r in self._runs.values()]
