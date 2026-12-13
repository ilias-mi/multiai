from conftest import chat, custom, said, save
from fastapi.testclient import TestClient

from multiai.api.app import create_app
from multiai.application.compaction import split
from multiai.domain.models import ChatMessage


def test_recent_messages_stay_and_start_with_a_user_message():
    messages = [ChatMessage(role=r, content='x' * 400) for r in ('user', 'assistant') * 3]  # 100 tokens each
    assert split(messages, 250) == 4
    assert split(messages, 50) == 6  # Nothing is small enough to keep.
    assert split(messages, 10_000) == 0


def test_a_long_chat_is_summarized_and_stays_complete(config, fake):
    config.compact_after_tokens = 1000
    fake.reply('Summarize this chat', 'They talked about kites.')
    fake.reply('coordinator of a team', 'Sure.')
    seen = []
    original = fake.stream

    async def recording(messages, info):
        seen.append(str(messages))
        async for item in original(messages, info):
            yield item

    fake.stream = recording
    with TestClient(create_app(config, fake), base_url='http://localhost') as client:
        save(client, 'agents', name='joker')
        first = 'kite ' * 900  # About 1100 tokens.
        assert not custom(chat(client, first), 'notice')  # There is no history yet.
        events = chat(client, 'and then?')
        assert custom(events, 'notice') and said(events) == [('coordinator', 'Sure.')]
        assert [u['llm_calls'] for u in custom(events, 'usage')] == [1, 1]  # Summary, then answer.
        assert 'They talked about kites.' in seen[-1] and 'kite kite' not in seen[-1]

        assert not custom(chat(client, 'more'), 'notice')  # Small again.
        assert 'They talked about kites.' in seen[-1] and 'and then?' in seen[-1]
        stored = client.get('/api/conversations/t1').json()
        assert stored['summarized'] == 2 and len(stored['messages']) == 6
        assert stored['messages'][0]['content'] == first


def test_a_failed_summary_does_not_end_the_turn(config, fake):
    config.compact_after_tokens = 1000
    fake.reply('Summarize this chat', '    ')
    fake.reply('coordinator of a team', 'Sure.')
    with TestClient(create_app(config, fake), base_url='http://localhost') as client:
        chat(client, 'kite ' * 900)
        events = chat(client, 'and then?')
        assert custom(events, 'agent_error') and said(events) == [('coordinator', 'Sure.')]
        assert client.get('/api/conversations/t1').json()['summarized'] == 0
