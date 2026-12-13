from conftest import chat, custom, said, save

DELEGATE = ('delegate', {'assignments': [{'agent': 'joker', 'task': 'a joke'}]})


def team_up(client, fake, **joker):
    save(client, 'skills', name='puns', description='Wordplay rules.', instructions='Use puns.')
    save(client, 'agents', name='joker', skills=['puns'], **joker)
    fake.reply('coordinator of a team', DELEGATE, 'Here is your joke.')
    fake.reply('You are joker', 'knock knock')


def test_only_the_coordinator_answers_by_default(client, fake):
    team_up(client, fake)
    events = chat(client, 'joke please')
    assert said(events) == [('coordinator', 'Here is your joke.')]
    assert custom(events, 'internal_text')  # Still visible in the activity view.
    assert events[-1]['type'] == 'RUN_FINISHED'


def test_toggled_agent_answers_in_chat_and_coordinator_stays_quiet(client, fake):
    team_up(client, fake, show_in_chat=True)
    events = chat(client, 'joke please')
    assert said(events) == [('joker', 'knock knock')]
    assert len([c for c in fake.calls if 'coordinator of a team' in c[0]]) == 1  # No wasted second request.


def test_coordinator_knows_skills_and_tools(client, fake):
    save(client, 'tools', name='shout', code='async def main():\n    return "A"')
    team_up(client, fake, tools=['shout'])
    chat(client, 'hi')
    instructions = fake.calls[0][0]
    assert 'skill puns: Wordplay rules.' in instructions
    assert 'tool shout: shout does things.' in instructions


def test_conversation_is_stored_and_used_as_history(client, fake):
    team_up(client, fake)
    chat(client, 'joke please')
    stored = client.get('/api/conversations/t1').json()
    assert [(m['role'], m['content']) for m in stored['messages']] == [
        ('user', 'joke please'),
        ('assistant', 'Here is your joke.'),
    ]
    assert [r['agent'] for r in stored['messages'][0]['trace']] == ['coordinator', 'joker']
    assert client.get('/api/conversations').json()[0]['title'] == 'joke please'
    assert client.delete('/api/conversations/t1').status_code == 204


def test_usage_is_reported_and_stored(client, fake):
    team_up(client, fake)
    reported = custom(chat(client, 'joke please'), 'usage')
    assert sorted(u['llm_calls'] for u in reported) == [1, 2]  # The joker once, the coordinator twice.
    assert all(u['input_tokens'] and u['output_tokens'] for u in reported)
    trace = client.get('/api/conversations/t1').json()['messages'][0]['trace']
    assert [r['usage']['llm_calls'] for r in trace] == [2, 1]


def test_folders_and_delete_all_over_http(client, fake):
    team_up(client, fake)
    chat(client, 'one')
    chat(client, 'two', thread='t2')
    assert client.put('/api/conversations/t1/folder', json={'folder': '  My   work '}).status_code == 204
    assert {c['id']: c['folder'] for c in client.get('/api/conversations').json()} == {'t1': 'My work', 't2': ''}
    assert client.put('/api/conversations/t1/folder', json={'folder': 'x' * 41}).status_code == 422
    assert client.put('/api/conversations/nope/folder', json={'folder': 'a'}).status_code == 404
    assert client.delete('/api/conversations').status_code == 204
    assert client.get('/api/conversations').json() == []


def test_direct_chat_with_an_agent(client, fake):
    team_up(client, fake)
    assert said(chat(client, 'hi', target='joker')) == [('joker', 'knock knock')]


def test_one_failing_agent_does_not_end_the_run(client, fake):
    team_up(client, fake)

    original = fake.stream

    async def broken(messages, info):
        if 'You are joker' in (info.instructions or ''):
            raise RuntimeError('boom')
        async for item in original(messages, info):
            yield item

    fake.stream = broken
    events = chat(client, 'joke')
    assert custom(events, 'agent_error')[0]['message'] == 'boom'
    assert said(events) == [('coordinator', 'Here is your joke.')]
