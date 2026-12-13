"""The Studio: draft things with AI and try them before they are saved."""

from collections.abc import AsyncIterable, Callable
from typing import Any, Literal

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.messages import AgentStreamEvent, PartDeltaEvent, PartStartEvent, ToolCallPart, ToolCallPartDelta
from pydantic_core import from_json

from ..domain import events, models
from ..domain.errors import Invalid
from ..domain.ports import McpInspector, ModelProvider, SettingsRepository, ToolRun, ToolSandbox
from .catalog import CatalogService
from .history import as_history
from .team import Team

TESTER = models.Agent(
    name='skill-tester',
    description='Tries a skill.',
    instructions='You are a helpful assistant.',
)

GUIDE = {
    models.Kind.AGENT: (
        'The description is how a coordinator decides when to delegate to the agent. Only refer to skills, tools '
        'and MCP servers from the lists below, and only if they help.'
    ),
    models.Kind.SKILL: 'A skill is a reusable set of instructions that an agent follows. It cannot run code.',
    models.Kind.TOOL: (
        'A tool is real Python run by the Monty sandbox. Define `async def main(...)` with keyword arguments that '
        'match `parameters`, and return text or JSON-compatible data. Only these standard modules exist: math, re, '
        'json, datetime, asyncio. There are no third-party packages, files or environment variables, and classes '
        'may be unsupported: use plain functions. For HTTP, call `await http_get(url, params=None)`, which returns '
        'the response body as text (parse it with json.loads); list every host name in `allowed_hosts`. Only use '
        'public APIs that need no key. Give realistic `test_args`.'
    ),
}


class StudioService:
    def __init__(
        self,
        team: Team,
        catalog: CatalogService,
        settings: SettingsRepository,
        provider: ModelProvider,
        sandbox: ToolSandbox,
        inspector: McpInspector,
    ):
        self.team, self.catalog, self.settings = team, catalog, settings
        self.provider, self.sandbox, self.inspector = provider, sandbox, inspector

    async def draft(
        self,
        kind: models.Kind,
        wish: str,
        current: dict[str, Any] | None,
        on_partial: Callable[[dict[str, Any]], None] = lambda _: None,
    ) -> models.Named:
        """A new or revised draft. Nothing is saved."""
        if kind not in GUIDE:
            raise Invalid('MCP servers are configured, not generated')
        catalog, settings = await self.catalog.snapshot(), await self.settings.get()

        def listing(of: models.Kind) -> str:
            return '\n'.join(f'- {i.name}: {i.description}' for i in catalog.all(of)) or '(none)'

        instructions = (
            f"You design one {kind.value.rstrip('s')} for a multi-agent chat app from the user's wish. Write "
            f'concrete, concise content and a one-line description.\n{GUIDE[kind]}\n'
            f'When creating, avoid these existing names: {", ".join(catalog.items[kind]) or "(none)"}. '
            'When revising a draft, keep its name unless asked to change it.'
        )
        if kind == models.Kind.AGENT:
            instructions += ''.join(
                f'\n\nExisting {label}:\n{listing(of)}'
                for label, of in (
                    ('skills', models.Kind.SKILL),
                    ('tools', models.Kind.TOOL),
                    ('mcp_servers', models.Kind.MCP),
                )
            )
        builder = Agent(
            self.provider.model(settings.model, settings.effort),
            name=f'{kind.value}-builder',
            output_type=models.MODEL_OF[kind],
            instructions=instructions,
            retries=3,
        )

        @builder.output_validator
        async def works(item: models.Named) -> models.Named:
            if isinstance(item, models.Agent):
                for reference, of in models.AGENT_REFERENCES.items():
                    setattr(item, reference, [n for n in getattr(item, reference) if n in catalog.items[of]])
            if isinstance(item, models.Tool):
                if problem := self.sandbox.check(item):
                    raise ModelRetry(f'The code does not run: {problem}')
                # Code with network access is only run when the user asks, after seeing the hosts.
                if not item.allowed_hosts:
                    result = await self.sandbox.run(item, item.test_args, network=False)
                    if not result.ok:
                        raise ModelRetry(f'Running it with test_args failed: {result.error}')
            return item

        async def forward(_: RunContext[object], stream: AsyncIterable[AgentStreamEvent]) -> None:
            args = ''
            async for event in stream:
                if isinstance(event, PartStartEvent) and isinstance(event.part, ToolCallPart):
                    args = event.part.args if isinstance(event.part.args, str) else ''
                elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, ToolCallPartDelta):
                    if isinstance(event.delta.args_delta, str):
                        args += event.delta.args_delta
                else:
                    continue
                try:
                    partial = from_json(args, allow_partial='trailing-strings')
                except ValueError:
                    continue
                if isinstance(partial, dict):
                    on_partial(partial)

        prompt = wish if not current else f'Current draft:\n{current}\n\nChange it as follows: {wish}'
        result = await builder.run(prompt, event_stream_handler=forward)
        return result.output

    async def try_draft(
        self,
        kind: models.Kind,
        draft: dict[str, Any],
        message: str,
        history: list[models.ChatMessage],
        emit: events.Emit,
        *,
        via: Literal['direct', 'team'] = 'direct',
        agent: str | None = None,
    ) -> None:
        """Chat with a draft. It is added to a copy of the catalog, so nothing is written."""
        catalog, settings = await self.catalog.snapshot(), await self.settings.get()
        item = self.catalog.parse(kind, {**draft, 'enabled': True}, catalog)
        catalog = catalog.with_item(kind, item)

        if isinstance(item, models.Agent):
            subject = item
        else:
            base = catalog.get(models.Kind.AGENT, agent) if agent else TESTER
            if base is None:
                raise Invalid(f'There is no agent "{agent}"')
            reference = next(r for r, of in models.AGENT_REFERENCES.items() if of == kind)
            subject = base.model_copy(
                update={reference: list(dict.fromkeys([*getattr(base, reference), item.name])), 'enabled': True}
            )
        catalog = catalog.with_item(models.Kind.AGENT, subject)

        await self.team.run(
            message,
            history=as_history(history),
            catalog=catalog,
            settings=settings,
            emit=emit,
            target=models.COORDINATOR if via == 'team' else subject.name,
        )

    async def _parse(self, kind: models.Kind, draft: dict[str, Any]) -> Any:
        return self.catalog.parse(kind, draft, await self.catalog.snapshot())

    async def run_tool(self, draft: dict[str, Any], args: dict[str, Any]) -> ToolRun:
        return await self.sandbox.run(await self._parse(models.Kind.TOOL, draft), args)

    async def list_mcp_tools(self, draft: dict[str, Any]) -> list[dict[str, Any]]:
        server = await self._parse(models.Kind.MCP, draft)
        try:
            return await self.inspector.list_tools(server)
        except Exception as error:
            raise Invalid(f'Could not connect: {error}') from error

    async def call_mcp_tool(self, draft: dict[str, Any], tool: str, args: dict[str, Any]) -> Any:
        server = await self._parse(models.Kind.MCP, draft)
        try:
            return await self.inspector.call(server, tool, args)
        except Exception as error:
            raise Invalid(f'The call failed: {error}') from error
