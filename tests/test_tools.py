import sys
import textwrap

from conftest import chat, custom, save

ADD = {
    'name': 'add',
    'description': 'Adds.',
    'code': 'async def main(a: int, b: int):\n    print("adding")\n    return a + b',
    'parameters': {'type': 'object', 'properties': {'a': {'type': 'integer'}, 'b': {'type': 'integer'}}},
}


def run_tool(client, draft, args):
    return client.post('/api/studio/tool-run', json={'draft': draft, 'args': args}).json()


def test_agent_calls_a_python_tool(client, fake):
    save(client, 'tools', **ADD)
    save(client, 'agents', name='math', tools=['add'])
    fake.reply('You are math', ('add', {'a': 2, 'b': 3}), 'five')
    events = chat(client, '2+3', target='math')
    assert custom(events, 'tool_result') == [
        {'invocation': custom(events, 'tool_call')[0]['invocation'], 'call_id': 'call-0', 'tool': 'add',
         'result': '5', 'ok': True}
    ]  # fmt: skip


def test_draft_tool_runs_before_saving(client):
    result = run_tool(client, ADD, {'a': 1, 'b': 2})
    assert result['ok'] and result['output'] == 3 and result['logs'] == 'adding\n'
    assert client.get('/api/state').json()['catalog']['tools'] == []


def test_sandbox_blocks_the_machine_and_unlisted_hosts(client):
    for code in (
        'import os\nasync def main():\n    return os.environ["HOME"]',
        'async def main():\n    return open("/etc/passwd").read()',
        'async def main():\n    return await http_get("https://not-allowed.example/")',
    ):
        result = run_tool(client, {**ADD, 'code': code}, {})
        assert not result['ok'], code


def test_local_addresses_are_refused_even_if_listed(client):
    draft = {**ADD, 'code': 'async def main():\n    return await http_get("http://127.0.0.1/")',
             'allowed_hosts': ['127.0.0.1']}  # fmt: skip
    assert 'local address' in run_tool(client, draft, {})['error']


def test_endless_code_is_stopped(client):
    result = run_tool(client, {**ADD, 'code': 'async def main():\n    while True:\n        pass'}, {})
    assert not result['ok'] and 'time limit' in result['error']


def test_code_that_does_not_parse_cannot_be_saved(client):
    response = client.put('/api/catalog/tools', json={**ADD, 'code': 'async def main(:'})
    assert response.status_code == 422


def mcp_server(tmp_path):
    script = tmp_path / 'server.py'
    script.write_text(
        textwrap.dedent("""
        import os
        from fastmcp import FastMCP
        mcp = FastMCP('demo')

        @mcp.tool
        def greet(name: str) -> str:
            'Greet someone.'
            return f'{os.environ.get("GREETING", "hello")} {name}'

        mcp.run(show_banner=False)
        """)
    )
    return {'name': 'demo', 'description': 'Greets.', 'transport': 'stdio', 'command': sys.executable,
            'args': [str(script)], 'env': {'GREETING': 'moin'}}  # fmt: skip


def test_mcp_server_can_be_tried_then_used_by_an_agent(client, fake, tmp_path):
    server = mcp_server(tmp_path)
    tools = client.post('/api/studio/mcp/tools', json={'draft': server}).json()
    assert [t['name'] for t in tools] == ['greet']
    assert tools[0]['parameters']['properties'] == {'name': {'type': 'string'}}

    save(client, 'mcp', **server)
    save(client, 'agents', name='greeter', mcp_servers=['demo'])
    fake.reply('You are greeter', ('demo_greet', {'name': 'Ada'}), 'done')
    events = chat(client, 'greet Ada', target='greeter')
    assert custom(events, 'tool_result')[0]['result'] == 'moin Ada'


def test_literal_secrets_are_masked_and_kept(client, tmp_path):
    server = {**mcp_server(tmp_path), 'env': {'TOKEN': 'secret', 'OTHER': '${HOME}'}}
    shown = save(client, 'mcp', **server)
    assert shown['env'] == {'TOKEN': '••••', 'OTHER': '${HOME}'}
    save(client, 'mcp', **{**server, 'env': shown['env']})
    assert 'TOKEN: secret' in (tmp_path / 'catalog' / 'mcp' / 'demo.md').read_text()


def test_unreachable_server_is_reported_and_the_agent_still_answers(client, fake):
    save(client, 'mcp', name='gone', transport='stdio', command='/does/not/exist')
    save(client, 'agents', name='lonely', mcp_servers=['gone'])
    events = chat(client, 'hi', target='lonely')
    assert 'gone' in custom(events, 'notice')[0]['message']
    assert events[-1]['type'] == 'RUN_FINISHED'
