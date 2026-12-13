from conftest import chat, save


def test_a_chat_deleted_while_it_is_answering_stays_deleted(client, fake):
    original = fake.stream

    async def delete_meanwhile(messages, info):
        if len(fake.calls):
            await client.app.state.services.chat.delete_all()
        async for item in original(messages, info):
            yield item

    chat(client, 'first')
    fake.stream = delete_meanwhile
    chat(client, 'second')
    assert client.get('/api/conversations').json() == []


def test_names_the_app_uses_itself_are_reserved(client):
    for name in ('coordinator', 'compaction'):
        body = {'name': name, 'description': 'x', 'instructions': 'x'}
        assert client.put('/api/catalog/agents', json=body).status_code == 422
    save(client, 'skills', name='compaction')  # Only agents share the activity view with them.
