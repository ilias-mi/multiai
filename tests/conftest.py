import json

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelRequest, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from multiai.api.app import create_app
from multiai.settings import Settings


class FakeModel:
    """A scripted model. `calls` records what every agent was told."""

    def __init__(self):
        self.calls = []  # (instructions, tool names)
        self.script = {}  # marker found in the instructions -> list of replies, one per model request

    def reply(self, marker, *replies):
        """A reply is a string, or ('tool_name', arguments)."""
        self.script[marker] = list(replies)

    async def stream(self, messages, info):
        instructions = info.instructions or ''
        self.calls.append((instructions, [t.name for t in info.function_tools]))
        step = sum(
            1 for m in messages if isinstance(m, ModelRequest) and any(isinstance(p, ToolReturnPart) for p in m.parts)
        )
        for marker, replies in self.script.items():
            if marker in instructions:
                reply = replies[min(step, len(replies) - 1)]
                break
        else:
            reply = 'ok'
        if info.output_tools:  # The Studio builder.
            text = json.dumps(reply[1])
            yield {0: DeltaToolCall(name=info.output_tools[0].name, json_args=text[:40])}
            yield {0: DeltaToolCall(json_args=text[40:])}
        elif isinstance(reply, tuple):
            yield {0: DeltaToolCall(name=reply[0], json_args=json.dumps(reply[1]), tool_call_id=f'call-{step}')}
        else:
            yield reply[:2]
            yield reply[2:]

    def model(self, name, effort):
        return FunctionModel(stream_function=self.stream, model_name=name)


@pytest.fixture
def fake():
    return FakeModel()


@pytest.fixture
def config(tmp_path):
    return Settings(catalog_dir=tmp_path / 'catalog', data_dir=tmp_path / 'data', allowed_hosts='localhost')


@pytest.fixture
def client(config, fake):
    with TestClient(create_app(config, fake), base_url='http://localhost') as client:
        yield client


def save(client, kind, **item):
    item.setdefault('description', f'{item["name"]} does things.')
    if kind in ('agents', 'skills'):
        item.setdefault('instructions', f'You are {item["name"]}.')
    response = client.put(f'/api/catalog/{kind}', json=item)
    assert response.status_code == 200, response.text
    return response.json()


def sse(response):
    assert response.status_code == 200, response.text
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]


def chat(client, text, *, thread='t1', target=None):
    body = {
        'threadId': thread, 'runId': 'r', 'state': {}, 'tools': [], 'context': [],
        'messages': [{'id': '1', 'role': 'user', 'content': text}],
        'forwardedProps': {'target': target} if target else {},
    }  # fmt: skip
    return sse(client.post('/api/agui', json=body))


def custom(events, name):
    return [e['value'] for e in events if e['type'] == 'CUSTOM' and e['name'] == name]


def said(events):
    """The chat as the user sees it: [(agent, text)]."""
    messages = {}
    for e in events:
        if e['type'] == 'TEXT_MESSAGE_START':
            messages[e['messageId']] = [e['name'], '']
        elif e['type'] == 'TEXT_MESSAGE_CONTENT':
            messages[e['messageId']][1] += e['delta']
    return [tuple(m) for m in messages.values()]
