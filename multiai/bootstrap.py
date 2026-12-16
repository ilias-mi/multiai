"""The composition root: the only place that knows which implementations are used."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from .application.assistant import StudioAssistant
from .application.catalog import CatalogService
from .application.chat import ChatService
from .application.compaction import Compactor
from .application.factory import AgentFactory
from .application.requests import RequestService
from .application.studio import StudioService
from .application.team import Team
from .domain.ports import ModelProvider, SettingsRepository
from .infrastructure.llm.provider import PROVIDERS
from .infrastructure.storage.files import (
    FileCatalogRepository,
    FileConversationRepository,
    FileRequestRepository,
    FileSettingsRepository,
)
from .infrastructure.tools.mcp import McpConnector
from .infrastructure.tools.python import MontySandbox, PythonToolsetFactory
from .settings import Settings


@dataclass
class Services:
    config: Settings
    catalog: CatalogService
    chat: ChatService
    studio: StudioService
    requests: RequestService
    settings: SettingsRepository


@asynccontextmanager
async def services(config: Settings, provider: ModelProvider | None = None) -> AsyncIterator[Services]:
    # Storage is chosen here and nowhere else: a database means four other classes on these lines.
    catalog_repository = FileCatalogRepository(config.catalog_dir)
    settings = FileSettingsRepository(config.data_dir / 'settings.json')
    conversations = FileConversationRepository(config.data_dir / 'conversations')
    requests = FileRequestRepository(config.data_dir / 'requests')

    provider = provider or PROVIDERS[config.backend]()
    async with MontySandbox() as sandbox:
        mcp = McpConnector(allow_stdio=config.allow_stdio_mcp)
        # A new way to give agents tools is one more factory in this list.
        factory = AgentFactory(provider, [PythonToolsetFactory(sandbox), mcp])
        team = Team(factory, provider)
        catalog = CatalogService(catalog_repository, sandbox, allow_stdio_mcp=config.allow_stdio_mcp)
        studio = StudioService(team, catalog, settings, provider, sandbox, mcp)
        assistant = StudioAssistant(team, studio, catalog, settings, provider, mcp)
        creation = RequestService(requests, assistant, catalog)
        await creation.resume()
        try:
            yield Services(
                config=config,
                catalog=catalog,
                chat=ChatService(
                    team, catalog_repository, settings, conversations, Compactor(provider, config.compact_after_tokens)
                ),
                studio=studio,
                requests=creation,
                settings=settings,
            )
        finally:
            await creation.close()
