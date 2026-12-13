"""Conversations: run a turn and remember it."""

import asyncio
import logging

from pydantic_ai.messages import ModelMessage

from ..domain import events, models
from ..domain.errors import Invalid
from ..domain.ports import CatalogRepository, ConversationRepository, SettingsRepository
from .compaction import Compactor
from .history import as_history
from .team import Reply, Team
from .trace import Trace

log = logging.getLogger(__name__)

MAX_MESSAGE = 20_000
MAX_FOLDER = 40


class ChatService:
    def __init__(
        self,
        team: Team,
        catalog: CatalogRepository,
        settings: SettingsRepository,
        conversations: ConversationRepository,
        compactor: Compactor,
    ):
        self.team, self.catalog, self.settings, self.conversations = team, catalog, settings, conversations
        self.compactor = compactor
        self._running: dict[object, str] = {}  # Turns in progress -> their conversation, unless it was deleted.

    async def turn(self, conversation_id: str, message: str, target: str, emit: events.Emit) -> None:
        if not message.strip() or len(message) > MAX_MESSAGE:
            raise Invalid(f'A message must have 1 to {MAX_MESSAGE} characters')
        catalog, settings = await self.catalog.snapshot(), await self.settings.get()
        stored = await self.conversations.get(conversation_id)
        trace = Trace()
        replies: list[Reply] = []

        def record(event: events.Event) -> None:
            trace.add(event)
            emit(event)

        this_turn = object()
        self._running[this_turn] = conversation_id
        try:
            history: list[ModelMessage] = []
            if stored:
                if compacted := await self.compactor.compact(stored, message, settings, record):
                    stored.summary, stored.summarized = compacted
                    await self.conversations.compact(conversation_id, *compacted)
                history = as_history(stored.messages[stored.summarized :], stored.summary)
            await self.team.run(
                message,
                history=history,
                catalog=catalog,
                settings=settings,
                emit=record,
                target=target,
                replies=replies,
            )
        finally:
            # Also keep what was done when the user pressed stop or something failed.
            said = [models.ChatMessage(role='assistant', agent=r.agent, content=r.content) for r in replies]
            asked = models.ChatMessage(role='user', content=message, trace=trace.entries())
            if self._running.pop(this_turn, None) is not None:
                await asyncio.shield(self.conversations.append(conversation_id, [asked, *said]))

    async def recent(self) -> list[models.Conversation]:
        return await self.conversations.recent()

    async def get(self, id: str) -> models.Conversation | None:
        return await self.conversations.get(id)

    async def move(self, id: str, folder: str) -> bool:
        folder = ' '.join(folder.split())
        if len(folder) > MAX_FOLDER:
            raise Invalid(f'A folder name has at most {MAX_FOLDER} characters')
        return await self.conversations.move(id, folder)

    async def delete_all(self) -> None:
        self._running.clear()
        await self.conversations.delete_all()

    async def delete(self, id: str) -> bool:
        self._running = {turn: of for turn, of in self._running.items() if of != id}
        return await self.conversations.delete(id)
