"""One turn of the team: the coordinator delegates, the agents work, the coordinator answers."""

import asyncio
import logging
import uuid
from dataclasses import dataclass, field

from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.messages import ModelMessage

from ..domain import events, models
from ..domain.errors import NotFound
from ..domain.ports import ModelProvider
from .factory import AgentFactory
from .runner import run_agent

log = logging.getLogger(__name__)


class Assignment(BaseModel):
    agent: str = Field(description='Name of the agent.')
    task: str = Field(description='Self-contained task. The agent cannot see the conversation.')


@dataclass(frozen=True)
class Reply:
    """Text that belongs in the chat."""

    agent: str
    content: str


@dataclass
class Turn:
    """State of one turn, shared between the coordinator and its delegations."""

    catalog: models.Catalog
    settings: models.AppSettings
    emit: events.Emit
    replies: list[Reply] = field(default_factory=list)
    read_only: bool = False  # Agents get only the tools that cannot change anything.
    delegated: int = 0
    hidden: int = 0  # Delegations whose result the coordinator still has to pass on.


def describe_team(catalog: models.Catalog) -> str:
    """What the coordinator knows about its agents, including their skills and tools."""
    lines = []
    for agent in catalog.team():
        lines.append(f'- {agent.name}: {agent.description}' + (' (replies to the user itself)' * agent.show_in_chat))
        for label, reference in (('skill', 'skills'), ('tool', 'tools'), ('tool server', 'mcp_servers')):
            lines += [f'    {label} {i.name}: {i.description}' for i in catalog.used_by(agent, reference)]
    return '\n'.join(lines) or '(no agents yet)'


class Team:
    def __init__(self, factory: AgentFactory, provider: ModelProvider):
        self.factory, self.provider = factory, provider

    async def run(
        self,
        message: str,
        *,
        history: list[ModelMessage],
        catalog: models.Catalog,
        settings: models.AppSettings,
        emit: events.Emit,
        target: str = models.COORDINATOR,
        replies: list[Reply] | None = None,
        read_only: bool = False,
    ) -> list[Reply]:
        """Answer `message`. `replies` is filled as work completes, so a cancelled turn keeps what finished."""
        turn = Turn(catalog, settings, emit, replies if replies is not None else [], read_only=read_only)
        if target != models.COORDINATOR:
            spec = catalog.get(models.Kind.AGENT, target)
            if spec is None or not spec.enabled:
                raise NotFound(f'There is no agent "{target}"')
            await self._invoke(turn, spec, message, visible=True, history=history)
        else:
            await self._coordinate(turn, message, history)
        return turn.replies

    async def _coordinate(self, turn: Turn, message: str, history: list[ModelMessage]) -> None:
        async def delegate(ctx: RunContext[Turn], assignments: list[Assignment]) -> str:
            """Give tasks to agents. Tasks in one call run in parallel."""
            team = {a.name: a for a in ctx.deps.catalog.team()}
            if not assignments or any(a.agent not in team for a in assignments):
                raise ModelRetry(f'Assign at least one of these agents: {", ".join(team) or "(none exist)"}')
            results = await asyncio.gather(*(self._delegated(ctx.deps, team[a.agent], a.task) for a in assignments))
            return '\n\n'.join(results)

        instructions = f'{turn.settings.coordinator_instructions}\n\nYour team:\n{describe_team(turn.catalog)}'
        coordinator: Agent[Turn, str] = Agent(
            self.provider.model(turn.settings.model, turn.settings.effort),
            name=models.COORDINATOR,
            deps_type=Turn,
            instructions=instructions,
            tools=[delegate],
            retries=2,
        )
        invocation = uuid.uuid4().hex
        turn.emit(events.AgentStarted(invocation, models.COORDINATOR, visible=True))
        written: list[str] = []

        def emit(event: events.Event) -> None:
            if isinstance(event, events.TextDelta):
                written.append(event.text)
            turn.emit(event)

        try:
            await run_agent(
                coordinator,
                message,
                invocation=invocation,
                visible=True,
                emit=emit,
                history=history,
                deps=turn,
                # When every agent already answered the user, there is nothing left to say.
                stop=lambda: turn.delegated > 0 and turn.hidden == 0,
            )
        finally:
            if written:
                turn.replies.append(Reply(models.COORDINATOR, ''.join(written)))
        turn.emit(events.AgentFinished(invocation, models.COORDINATOR))

    async def _delegated(self, turn: Turn, spec: models.Agent, task: str) -> str:
        turn.delegated += 1
        try:
            text = await self._invoke(turn, spec, task, visible=spec.show_in_chat)
        except Exception as error:  # One failing agent must not take the others down.
            turn.hidden += 1  # The coordinator has to explain it.
            return f'[{spec.name}] failed: {error}'
        if spec.show_in_chat:
            return f'[{spec.name}] (already shown to the user, do not repeat)\n{text}'
        turn.hidden += 1
        return f'[{spec.name}]\n{text}'

    async def _invoke(
        self,
        turn: Turn,
        spec: models.Agent,
        task: str,
        *,
        visible: bool,
        history: list[ModelMessage] | None = None,
    ) -> str:
        invocation = uuid.uuid4().hex
        turn.emit(
            events.AgentStarted(
                invocation,
                spec.name,
                visible,
                task,
                tuple(i.name for i in turn.catalog.used_by(spec, 'skills')),
                tuple(i.name for r in ('tools', 'mcp_servers') for i in turn.catalog.used_by(spec, r)),
            )
        )
        written: list[str] = []

        def emit(event: events.Event) -> None:
            if isinstance(event, events.TextDelta):
                written.append(event.text)
            turn.emit(event)

        try:
            opened = self.factory.open(spec, turn.catalog, turn.settings, turn.emit, read_only=turn.read_only)
            async with opened as agent:
                text = await run_agent(agent, task, invocation=invocation, visible=visible, emit=emit, history=history)
        except Exception as error:
            log.exception('Agent %s failed', spec.name)
            turn.emit(events.AgentFailed(invocation, spec.name, str(error)))
            raise
        finally:
            if visible and written:
                turn.replies.append(Reply(spec.name, ''.join(written)))
        turn.emit(events.AgentFinished(invocation, spec.name))
        return text
