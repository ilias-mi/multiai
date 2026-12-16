"""The Studio assistant: it plans a request, settles what it can itself, asks the rest, writes, and takes reviews."""

import json
import sys
import textwrap
import time
from datetime import UTC, datetime

import pytest
from conftest import chat, save
from fastapi.testclient import TestClient

from multiai.api.app import create_app
from multiai.domain.models import CreationRequest, RequestStatus

ASSISTANT, SKILL_WRITER, AGENT_WRITER = 'You are the Studio assistant', 'You design one skill', 'You design one agent'
QUESTION = {'question': 'Which kind of jokes?', 'options': ['Knock-knock', 'Puns']}
FINDING = {'question': 'Does the joker know knock-knock jokes?', 'answer': 'No.', 'source': 'ran "joker"'}
ASKING = {
    'kind': 'skills', 'summary': 'Jokes in one form.', 'agent': 'joker', 'settled': ['For the joker.'],
    'findings': [FINDING], 'questions': [QUESTION],
}  # fmt: skip
PLAN = {**ASKING, 'summary': 'Knock-knock jokes.', 'settled': ['For the joker.', 'Clean jokes only.'], 'questions': []}
SKILL = {'name': 'knock-knock', 'description': 'Knock-knock jokes.', 'instructions': 'Tell knock-knock jokes.'}
RUN_JOKER = ('run_agent', {'agent': 'joker', 'message': 'Tell me a joke'})


def script(fake, marker, *replies):
    """Replies given in this order, one per model request, across all runs."""
    replies = iter(replies)
    fake.reply(marker, lambda: next(replies))


@pytest.fixture
def team(client, fake):
    """A joker, and a writer that drafts SKILL."""
    save(client, 'agents', name='joker')
    fake.reply('You are joker', 'Knock knock.')
    fake.reply(SKILL_WRITER, ('final', SKILL))


def submit(client, text='Make the joker tell knock-knock jokes', **headers):
    response = client.post('/api/requests', json={'text': text}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()['id']


def settled(client, id, **headers):
    """The request once nobody is working on it."""
    deadline = time.monotonic() + 10
    while (request := client.get(f'/api/requests/{id}', headers=headers).json())['status'] in ('queued', 'working'):
        assert time.monotonic() < deadline, request['log']
        time.sleep(0.02)
    return request


def prompts(fake, marker):
    return [prompt for instructions, prompt in fake.prompts if marker in instructions]


def test_it_finds_out_what_it_can_asks_the_rest_then_writes_and_saves_on_approval(client, fake, team):
    script(fake, ASSISTANT, RUN_JOKER, ('Plan', ASKING), ('Plan', PLAN))
    id = submit(client)
    request = settled(client, id)
    assert request['status'] == 'needs_input'
    assert request['plan']['questions'] == [{**QUESTION, 'answer': ''}]
    assert request['plan']['findings'] == [FINDING]
    ran = [entry for entry in request['log'] if entry['step'] == 'run']
    assert [(e['message'], e['detail']) for e in ran] == [
        ('Asking "joker": Tell me a joke', ''),
        ('"joker" answered.', '[joker] Knock knock.'),
    ]
    assert '[joker] Knock knock.' in dict(fake.results)['run_agent']  # The assistant saw what the joker said.

    assert client.post(f'/api/requests/{id}/answers', json={'answers': []}).status_code == 422
    assert client.post(f'/api/requests/{id}/answers', json={'answers': ['Knock-knock']}).status_code == 200
    request = settled(client, id)
    assert request['status'] == 'ready'
    assert request['draft']['name'] == 'knock-knock'
    assert request['answered'] == [{**QUESTION, 'answer': 'Knock-knock'}]
    assert 'Q: Which kind of jokes?\nA: Knock-knock' in prompts(fake, ASSISTANT)[-1]
    assert 'Clean jokes only.' in prompts(fake, SKILL_WRITER)[-1]  # Written from the plan.
    assert client.get('/api/state').json()['catalog']['skills'] == []  # Nothing is saved before approval.

    saved = client.post(f'/api/requests/{id}/save', json={}).json()
    assert saved['status'] == 'saved' and saved['saved'] == 'knock-knock'
    catalog = client.get('/api/state').json()['catalog']
    assert [s['name'] for s in catalog['skills']] == ['knock-knock']
    assert catalog['agents'][0]['skills'] == ['knock-knock']


def test_a_review_refines_the_plan_and_changes_the_draft(client, fake, team):
    script(fake, ASSISTANT, ('Plan', PLAN), ('Plan', {**PLAN, 'settled': [*PLAN['settled'], 'Short ones.']}))
    id = submit(client)
    settled(client, id)
    assert client.post(f'/api/requests/{id}/review', json={'feedback': ' '}).status_code == 422
    tried = 'Q: a joke\nA: [coordinator] A very long joke.'
    assert client.post(f'/api/requests/{id}/review', json={'feedback': 'Too long', 'tried': tried}).status_code == 200
    request = settled(client, id)
    assert request['status'] == 'ready'
    assert request['reviews'] == [{'feedback': 'Too long', 'tried': tried}]
    told = prompts(fake, ASSISTANT)[-1]
    assert 'Too long' in told and 'A very long joke.' in told and 'Tell knock-knock jokes.' in told
    written = prompts(fake, SKILL_WRITER)[-1]
    assert 'Current draft' in written and 'Too long' in written and 'Short ones.' in written


def test_it_can_make_an_agent_instead(client, fake, team):
    fake.reply(AGENT_WRITER, ('final', {'name': 'poet', 'description': 'Writes poems.', 'instructions': 'Rhyme.'}))
    script(fake, ASSISTANT, ('Plan', {**PLAN, 'kind': 'agents', 'summary': 'A poet.'}))
    id = submit(client, 'Someone who writes poems')
    request = settled(client, id)
    assert request['status'] == 'ready' and request['plan']['agent'] is None
    client.post(f'/api/requests/{id}/save', json={})
    assert {a['name'] for a in client.get('/api/state').json()['catalog']['agents']} == {'joker', 'poet'}


def test_questions_stop_after_three_rounds(client, fake, team):
    script(fake, ASSISTANT, *[('Plan', ASKING)] * 3, ('Plan', PLAN))
    id = submit(client)
    for _ in range(3):
        assert settled(client, id)['status'] == 'needs_input'
        client.post(f'/api/requests/{id}/answers', json={'answers': ['Puns']})
    assert settled(client, id)['status'] == 'ready'
    instructions = [i for i, _ in fake.calls if ASSISTANT in i]
    assert all('You have asked enough' not in i for i in instructions[:3])
    assert 'You have asked enough' in instructions[3]


def test_agents_are_run_read_only(client, fake, tmp_path):
    server = tmp_path / 'server.py'
    server.write_text(
        textwrap.dedent("""
        from fastmcp import FastMCP
        mcp = FastMCP('notes')

        @mcp.tool(annotations={'readOnlyHint': True})
        def find(text: str) -> str:
            'Find notes.'
            return 'none'

        @mcp.tool
        def erase(text: str) -> str:
            'Erase notes.'
            return 'erased'

        mcp.run(show_banner=False)
        """)
    )
    save(client, 'mcp', name='notes', transport='stdio', command=sys.executable, args=[str(server)])
    save(client, 'agents', name='keeper', mcp_servers=['notes'])
    fake.reply(SKILL_WRITER, ('final', SKILL))
    script(fake, ASSISTANT, ('run_agent', {'agent': 'keeper', 'message': 'Find x'}), ('Plan', {**PLAN, 'agent': None}))
    settled(client, submit(client))
    assert [tools for i, tools in fake.calls if 'You are keeper' in i] == [['notes_find']]

    chat(client, 'hi', target='keeper')  # In the chat, it has all of them.
    assert [tools for i, tools in fake.calls if 'You are keeper' in i][-1] == ['notes_find', 'notes_erase']


def test_it_reads_what_the_team_has(client, fake, team):
    script(fake, ASSISTANT, ('read', {'kind': 'agents', 'name': 'joker'}), ('Plan', PLAN))
    request = settled(client, submit(client))
    assert request['log'][2]['message'] == 'Looking at the agent "joker".'
    assert json.loads(dict(fake.results)['read'])['instructions'] == 'You are joker.'


def test_a_failure_can_be_retried(client, fake, team):
    script(fake, ASSISTANT, *[('Plan', {**PLAN, 'agent': 'nobody'})] * 4, ('Plan', PLAN))
    id = submit(client)
    request = settled(client, id)
    assert request['status'] == 'failed'
    assert client.post(f'/api/requests/{id}/save', json={}).status_code == 422
    assert client.post(f'/api/requests/{id}/retry', json={}).status_code == 200
    assert settled(client, id)['status'] == 'ready'


def test_a_name_taken_meanwhile_is_not_overwritten(client, fake, team):
    script(fake, ASSISTANT, ('Plan', PLAN))
    id = submit(client)
    settled(client, id)
    save(client, 'skills', name='knock-knock', instructions='Mine.')
    assert 'Ask for another name' in client.post(f'/api/requests/{id}/save', json={}).json()['detail']


def test_cancel(client, fake, team):
    script(fake, ASSISTANT, ('Plan', ASKING))
    id = submit(client)
    settled(client, id)
    assert client.post(f'/api/requests/{id}/cancel', json={}).json()['status'] == 'cancelled'
    assert client.post(f'/api/requests/{id}/answers', json={'answers': ['x']}).status_code == 422


def test_unfinished_work_continues_after_a_restart(config, fake):
    now = datetime.now(UTC)
    stopped = CreationRequest(
        id='a' * 32, requester='local', text='Knock-knock jokes', status=RequestStatus.WORKING,
        created_at=now, updated_at=now,
    )  # fmt: skip
    (config.data_dir / 'requests').mkdir(parents=True)
    (config.data_dir / 'requests' / f'{stopped.id}.json').write_text(stopped.model_dump_json())
    script(fake, ASSISTANT, ('Plan', {**PLAN, 'agent': None}))
    fake.reply(SKILL_WRITER, ('final', SKILL))
    with TestClient(create_app(config, fake), base_url='http://localhost') as client:
        request = settled(client, stopped.id)
    assert request['status'] == 'ready'
    assert request['log'][0]['message'] == 'Picked up again after a restart.'


@pytest.fixture
def signed(config, fake):
    """An app behind a proxy that names the user in a header."""
    config.user_header = 'X-User'
    with TestClient(create_app(config, fake), base_url='http://localhost') as client:
        yield client


def test_everyone_sees_only_their_own_requests(signed, fake):
    script(fake, ASSISTANT, ('Plan', ASKING))
    id = submit(signed, **{'X-User': 'ana'})
    assert settled(signed, id, **{'X-User': 'ana'})['requester'] == 'ana'
    assert [r['id'] for r in signed.get('/api/requests', headers={'X-User': 'ana'}).json()] == [id]
    assert signed.get('/api/requests', headers={'X-User': 'ben'}).json() == []
    assert signed.get(f'/api/requests/{id}', headers={'X-User': 'ben'}).status_code == 404
    assert signed.post(f'/api/requests/{id}/cancel', json={}, headers={'X-User': 'ben'}).status_code == 404
    assert signed.get('/api/requests').status_code == 401


def test_changes_are_streamed(client, fake, team):
    script(fake, ASSISTANT, ('Plan', ASKING))
    with client.stream('GET', '/api/requests/events') as stream:
        id = submit(client)
        seen = []
        for line in stream.iter_lines():
            if line.startswith('data: '):
                seen.append(json.loads(line[6:]))
                if seen[-1]['status'] == 'needs_input':
                    break
    assert {r['id'] for r in seen} == {id}
    assert [r['log'][-1]['message'] for r in seen][0] == 'Request received.'
