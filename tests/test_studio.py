from conftest import custom, said, save, sse

DRAFT = {'name': 'chef', 'description': 'Cooks.', 'instructions': 'You are chef.', 'skills': ['nope']}


def files(config):
    return sorted(p for p in config.catalog_dir.rglob('*') if p.is_file())


def test_drafting_streams_drops_unknown_references_and_saves_nothing(client, fake, config):
    fake.reply('You design one agent', ('final', DRAFT))
    events = sse(client.post('/api/studio/draft', json={'kind': 'agents', 'wish': 'a chef'}))
    assert events[0]['type'] == 'partial' and events[-1]['type'] == 'draft'
    assert events[-1]['item']['skills'] == []
    assert files(config) == []


def try_draft(client, kind, draft, **extra):
    body = {'kind': kind, 'draft': draft, 'message': 'hello', **extra}
    return sse(client.post('/api/studio/test', json=body))


def test_unsaved_agent_can_be_chatted_with(client, fake, config):
    fake.reply('You are chef', 'soup')
    events = try_draft(client, 'agents', {**DRAFT, 'skills': []})
    assert said(events) == [('chef', 'soup')]
    assert files(config) == [] and client.get('/api/conversations').json() == []


def test_unsaved_agent_can_be_routed_to_by_the_coordinator(client, fake):
    fake.reply('coordinator of a team', ('delegate', {'assignments': [{'agent': 'chef', 'task': 'x'}]}), 'served')
    events = try_draft(client, 'agents', {**DRAFT, 'skills': []}, via='team')
    assert [a['agent'] for a in custom(events, 'agent_start')] == ['coordinator', 'chef']
    assert said(events) == [('coordinator', 'served')]


def test_unsaved_skill_is_given_to_the_tester(client, fake, config):
    skill = {'name': 'haiku', 'description': 'd', 'instructions': 'Answer as a haiku.'}
    try_draft(client, 'skills', skill)
    assert 'Answer as a haiku.' in fake.calls[-1][0]
    assert files(config) == []


def test_unsaved_tool_is_offered_to_a_chosen_agent(client, fake):
    save(client, 'agents', name='helper')
    try_draft(client, 'tools', {'name': 'noop', 'description': 'd', 'code': 'async def main():\n    return 1'},
              agent='helper')  # fmt: skip
    assert fake.calls[-1][1] == ['noop']


def test_on_demand_skill_is_offered_not_inlined(client, fake):
    skill = {'name': 'long', 'description': 'Rare.', 'instructions': 'SECRET-TEXT', 'load_on_demand': True}
    try_draft(client, 'skills', skill)
    instructions, tools = fake.calls[-1]
    assert 'SECRET-TEXT' not in instructions and 'load_capability' in tools
