import json

from conftest import chat, custom, said, save
from fastapi.testclient import TestClient

from multiai.api.app import create_app
from multiai.infrastructure.llm import claude_cli
from multiai.infrastructure.llm.provider import SubscriptionProvider


def test_subscription_model_streams_text_and_calls_tools(monkeypatch, config):
    """With tools present the CLI answers with a JSON wrapper; its text must still stream."""

    async def stream_cli(model, system, prompt, schema, effort='low'):
        if 'You are math' in system and schema:
            done = '"tool_result"' in prompt
            reply = {'text': 'It is 5.' if done else '', 'tool_calls': [] if done else [
                {'name': 'add', 'arguments': {'a': 2, 'b': 3}}]}  # fmt: skip
            raw = json.dumps(reply)
            for i in range(0, len(raw), 7):
                yield 'json', raw[i : i + 7]
            usage = {'input_tokens': 60, 'cache_read_input_tokens': 40, 'output_tokens': 7}
            yield 'result', {'structured_output': reply, 'usage': usage}

    monkeypatch.setattr(claude_cli, 'stream_cli', stream_cli)
    with TestClient(create_app(config, SubscriptionProvider()), base_url='http://localhost') as client:
        code = 'async def main(a: int, b: int):\n    return a + b'
        save(client, 'tools', name='add', code=code)
        save(client, 'agents', name='math', tools=['add'])
        events = chat(client, '2+3', target='math')
    assert custom(events, 'tool_result')[0]['result'] == '5'
    assert said(events) == [('math', 'It is 5.')]
    assert len([e for e in events if e['type'] == 'TEXT_MESSAGE_CONTENT']) > 1
    assert custom(events, 'usage')[0] | {'invocation': ''} == {
        'invocation': '', 'llm_calls': 2, 'input_tokens': 200, 'output_tokens': 14, 'cached_tokens': 80}  # fmt: skip
