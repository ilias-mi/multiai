"""The contract of the repository ports. A database implementation joins the fixtures and must pass as is."""

import pytest

from multiai.domain import models
from multiai.domain.models import Kind
from multiai.infrastructure.storage.files import (
    FileCatalogRepository,
    FileConversationRepository,
    FileSettingsRepository,
)


@pytest.fixture
def catalog(tmp_path):
    return FileCatalogRepository(tmp_path)


@pytest.fixture
def settings(tmp_path):
    return FileSettingsRepository(tmp_path / 'settings.json')


@pytest.fixture
def conversations(tmp_path):
    return FileConversationRepository(tmp_path / 'conversations')


ITEMS = [
    (Kind.SKILL, models.Skill(name='sk', description='Haiku: "5-7-5"', instructions='a\n---\nb')),
    (Kind.TOOL, models.Tool(name='to', description='d', code='async def main():\n    return 1')),
    (Kind.MCP, models.McpServer(name='mc', description='d', url='https://x.example/mcp', headers={'a': 'b'})),
    (Kind.AGENT, models.Agent(name='ag', description='d', instructions='i', show_in_chat=True)),
]


async def test_catalog_round_trip_and_delete(catalog):
    for kind, item in ITEMS:
        await catalog.save(kind, item)
    snapshot = await catalog.snapshot()
    for kind, item in ITEMS:
        assert snapshot.get(kind, item.name) == item
        assert await catalog.delete(kind, item.name) and not await catalog.delete(kind, item.name)
    assert not any((await catalog.snapshot()).items.values())


async def test_settings_round_trip(settings):
    assert await settings.get() == models.AppSettings()
    await settings.save(models.AppSettings(effort='high'))
    assert (await settings.get()).effort == 'high'


async def test_conversations(conversations):
    await conversations.append('a', [models.ChatMessage(role='user', content='first\nquestion')])
    await conversations.append('b', [models.ChatMessage(role='user', content='other')])
    await conversations.append('a', [models.ChatMessage(role='assistant', agent='x', content='answer')])
    assert [(c.id, c.title) for c in await conversations.recent()] == [('a', 'first question'), ('b', 'other')]
    assert [m.content for m in (await conversations.get('a')).messages] == ['first\nquestion', 'answer']
    assert await conversations.delete('a') and await conversations.get('a') is None


async def test_folders_and_delete_all(conversations):
    await conversations.delete_all()  # Nothing stored yet.
    for id in ('a', 'b'):
        await conversations.append(id, [models.ChatMessage(role='user', content=id)])
    before = await conversations.get('a')
    assert await conversations.move('a', 'Work') and not await conversations.move('missing', 'Work')
    await conversations.append('a', [models.ChatMessage(role='assistant', content='later')])
    assert (await conversations.get('a')).folder == 'Work'  # A new message does not take it out.
    assert await conversations.move('b', 'Work') and await conversations.move('b', '')
    assert (await conversations.get('b')).folder == ''
    assert before.folder == ''
    await conversations.delete_all()
    assert await conversations.recent() == []
