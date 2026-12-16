import json

import pytest
from fastapi.testclient import TestClient
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolCallPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from multiai.api.app import create_app
from multiai.settings import Settings


class FakeModel:
    """A scripted model. `calls` records what every agent was told."""

    def __init__(self):
        self.calls = []  # (instructions, tool names)
        self.prompts = []  # (instructions, the user prompt of that run)
        self.results = []  # (tool name, what it returned to the model)
        self.script = {}  # marker found in the instructions -> list of replies, one per model request

    def reply(self, marker, *replies):
        """A reply is a string, or ('tool_name', arguments), or a function returning one, called on each use.

        For structured output, a name that is not a tool picks the output type by its name, e.g. ('Plan', {...}).
        """
        self.script[marker] = list(replies)

    async def stream(self, messages, info):
        instructions = info.instructions or ''
        tools = [t.name for t in info.function_tools]
        self.calls.append((instructions, tools))
        prompts = (p.content for m in messages if isinstance(m, ModelRequest) for p in m.parts
                   if isinstance(p, UserPromptPart))  # fmt: skip
        self.prompts.append((instructions, next(prompts, '')))
        if isinstance(messages[-1], ModelRequest):
            self.results += [(p.tool_name, p.content) for p in messages[-1].parts if isinstance(p, ToolReturnPart)]
        step = sum(
            1 for m in messages if isinstance(m, ModelRequest) and any(isinstance(p, ToolReturnPart) for p in m.parts)
        )
        for marker, replies in self.script.items():
            if marker in instructions:
                reply = replies[min(step, len(replies) - 1)]
                break
        else:
            reply = 'ok'
        if callable(reply):
            reply = reply()
        if isinstance(reply, tuple) and (reply[0] in tools or not info.output_tools):
            yield {0: DeltaToolCall(name=reply[0], json_args=json.dumps(reply[1]), tool_call_id=f'call-{step}')}
        elif info.output_tools:  # Structured output, as from the Studio builder.
            text = json.dumps(reply[1])
            outputs = [t.name for t in info.output_tools]
            name = next((t for t in outputs if t.endswith(f'_{reply[0]}')), outputs[0])
            yield {0: DeltaToolCall(name=name, json_args=text[:40])}
            yield {0: DeltaToolCall(json_args=text[40:])}
        else:
            yield reply[:2]
            yield reply[2:]

    async def request(self, messages, info):
        """The same reply, not streamed."""
        text, call = '', {'tool_name': '', 'args': '', 'tool_call_id': None}
        async for chunk in self.stream(messages, info):
            if isinstance(chunk, str):
                text += chunk
            else:
                delta = chunk[0]
                call['tool_name'] = delta.name or call['tool_name']
                call['args'] += delta.json_args or ''
                call['tool_call_id'] = delta.tool_call_id or call['tool_call_id']
        return ModelResponse(parts=[ToolCallPart(**call) if call['tool_name'] else TextPart(text)])

    def model(self, name, effort):
        return FunctionModel(self.request, stream_function=self.stream, model_name=name)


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
