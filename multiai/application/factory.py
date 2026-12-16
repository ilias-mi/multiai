"""Build runnable Pydantic AI agents from catalog entries, saved or not."""

import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

from pydantic_ai import Agent as PydanticAgent
from pydantic_ai.capabilities import Capability

from ..domain import events, models
from ..domain.ports import ModelProvider, ToolsetFactory

log = logging.getLogger(__name__)


class AgentFactory:
    def __init__(self, provider: ModelProvider, toolsets: Sequence[ToolsetFactory]):
        self.provider, self.toolsets = provider, toolsets

    @asynccontextmanager
    async def open(
        self,
        spec: models.Agent,
        catalog: models.Catalog,
        settings: models.AppSettings,
        emit: events.Emit,
        *,
        read_only: bool = False,
    ) -> AsyncIterator[PydanticAgent[Any, str]]:
        """The agent with its tools connected. A tool that cannot be reached is left out and reported.

        With `read_only`, tools that could change something are left out.
        """
        instructions = spec.instructions
        on_demand: list[Capability[Any]] = []
        for skill in catalog.used_by(spec, 'skills'):
            if skill.load_on_demand:
                on_demand.append(
                    Capability(
                        id=skill.name,
                        description=skill.description,
                        instructions=skill.instructions,
                        defer_loading=True,
                    )
                )
            else:
                instructions += (
                    f'\n\n## Skill: {skill.name}\nUse when relevant: {skill.description}\n{skill.instructions}'
                )

        async with AsyncExitStack() as stack:
            connected = []
            for factory in self.toolsets:
                for item in catalog.used_by(spec, factory.reference):
                    try:
                        connected.append(await stack.enter_async_context(factory.open(item, read_only=read_only)))
                    except Exception as error:
                        log.warning('Cannot open %s for agent %s', item.name, spec.name, exc_info=True)
                        emit(events.Notice(f'{spec.name} runs without "{item.name}": {error}'))
            yield PydanticAgent(
                self.provider.model(spec.model or settings.model, settings.effort),
                name=spec.name,
                instructions=instructions,
                toolsets=connected,
                capabilities=on_demand,
                retries=2,
            )
