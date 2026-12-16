"""The Studio assistant: turns someone's request into a plan for a skill or agent, then has it written.

It may read everything the team has and run any agent read-only, so it settles what it can itself and asks the
requester only what they must decide. The Studio's drafting writes the result from the plan.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.usage import UsageLimits

from ..domain import events, models
from ..domain.ports import McpInspector, ModelProvider, SettingsRepository
from .catalog import CatalogService, mask
from .studio import StudioService
from .team import Team, describe_team
from .trace import Trace

RUN_TIMEOUT = 180  # Seconds one agent run may take, so that a stuck tool cannot hold the assistant forever.
MAX_RUNS = 6  # Agent runs per step of the assistant.
MAX_ROUNDS = 3  # Rounds of questions before it must decide the rest itself.
SHOWN = 1_500  # Characters of a tool result or agent output the assistant sees.

INSTRUCTIONS = """You are the Studio assistant of a multi-agent chat app. Someone asked for something new for the
team. You plan it, and a writer builds it from your plan. It becomes one of:
- a skill: instructions that an existing agent follows, such as a method, a checklist, a format or a voice. Prefer
  this when an agent of the team fits.
- an agent: a new member of the team with its own instructions. The coordinator delegates to it by its description,
  and it can use the existing skills, tools and MCP servers.

Work like this:
1. Write down what is settled: from the request, the requester's answers and what the app already has.
2. For each open point, first try to settle it yourself. `read` an agent, skill, tool or MCP server to see exactly
   what it does, or `run_agent` to see how an agent, or the whole team as "coordinator", behaves today. Runs are
   read-only: tools that could change something are left out. Put each point you settled in `findings`, with how.
3. {ask}
4. Return the plan. When it has no questions, the writer builds it from `summary` and `settled` alone, so make those
   complete and concrete.

When the requester reviewed a draft, work out what has to change (running agents can show what they saw), update the
plan, and only ask if their review leaves something open that they must decide. Keep earlier findings that still
matter."""

ASK = """Ask the requester only what you cannot find out and they must decide, such as purpose, audience, taste or
scope, and only where a wrong guess would make the result wrong. Choose everything else yourself (names, wording,
format, which agent) and put it in `settled`. Ask in plain, friendly words with 2 to 4 likely answers, the one you
recommend first. At most four questions."""
DECIDE = """You have asked enough: decide the open points yourself, say so in `settled`, and ask nothing."""

Note = Callable[..., Awaitable[None]]  # (step, message, detail='') -> None: tells the requester what happens.


@dataclass
class Work:
    """What one step of the assistant works with."""

    catalog: models.Catalog
    settings: models.AppSettings
    note: Note
    runs: int = 0


class StudioAssistant:
    def __init__(
        self,
        team: Team,
        studio: StudioService,
        catalog: CatalogService,
        settings: SettingsRepository,
        provider: ModelProvider,
        inspector: McpInspector,
    ):
        self.team, self.studio, self.catalog, self.settings = team, studio, catalog, settings
        self.provider, self.inspector = provider, inspector

    async def plan(self, request: models.CreationRequest, note: Note) -> models.Plan:
        """The plan as it stands with everything known so far. It has questions if the requester must decide."""
        work = Work(await self.catalog.snapshot(), await self.settings.get(), note)
        may_ask = request.rounds < MAX_ROUNDS
        assistant = Agent(
            self.provider.model(work.settings.model, work.settings.effort),
            name='studio-assistant',
            deps_type=Work,
            output_type=models.Plan,
            instructions=INSTRUCTIONS.format(ask=ASK if may_ask else DECIDE),
            tools=[self._read_tool(), self._run_tool()],
            retries=3,
        )

        @assistant.output_validator
        def valid(plan: models.Plan) -> models.Plan:
            team = {a.name for a in work.catalog.team()}
            if plan.kind == models.Kind.AGENT:
                plan.agent = None
            elif plan.agent and plan.agent not in team:
                raise ModelRetry(f'`agent` must be one of {", ".join(sorted(team)) or "(none)"}, or empty.')
            if plan.questions and not may_ask:
                raise ModelRetry(DECIDE)
            if not plan.questions and not plan.settled:
                raise ModelRetry('`settled` must say everything the writer needs.')
            for question in plan.questions:
                question.answer = ''
            return plan

        result = await assistant.run(
            describe(request, work.catalog, work.settings), deps=work, usage_limits=UsageLimits(request_limit=30)
        )
        return result.output

    async def write(self, request: models.CreationRequest) -> models.Named:
        """The first draft, or the current one changed to match the plan."""
        plan = request.plan
        assert plan and not plan.questions
        wish = f'{plan.summary}\n\nWhat is settled:\n' + '\n'.join(f'- {s}' for s in plan.settled)
        if plan.agent and (agent := (await self.catalog.snapshot()).get(models.Kind.AGENT, plan.agent)):
            wish += f'\n\nThe agent "{agent.name}" will follow it. That agent: {agent.description}'
        if request.draft is None:
            return await self.studio.draft(plan.kind, wish, None)
        change = 'Make it match this plan.'
        if request.reviews:
            change += f' The requester said about the current draft: {request.reviews[-1].feedback}'
        return await self.studio.draft(plan.kind, f'{change}\n\n{wish}', request.draft)

    def _read_tool(self) -> Callable[..., Awaitable[str]]:
        async def read(ctx: RunContext[Work], kind: models.Kind, name: str) -> str:
            """Everything about one agent, skill, tool or MCP server. For an MCP server, also the tools it offers."""
            item = ctx.deps.catalog.get(kind, name)
            if item is None:
                names = ', '.join(ctx.deps.catalog.items[kind]) or '(none)'
                raise ModelRetry(f'There is no {kind.value} "{name}". There are: {names}')
            await ctx.deps.note('look', f'Looking at the {LABEL[kind]} "{name}".')
            data: dict[str, Any] = mask(item)
            if isinstance(item, models.McpServer):
                try:
                    data['offers'] = await self.inspector.list_tools(item)
                except Exception as error:
                    data['offers'] = f'Could not connect: {error}'
            return json.dumps(data, indent=2, default=str)

        return read

    def _run_tool(self) -> Callable[..., Awaitable[str]]:
        async def run_agent(ctx: RunContext[Work], agent: str, message: str) -> str:
            """Send a message to an agent, or to "coordinator" for the whole team as in the chat, and see what it
            does. Read-only: tools that could change something are left out."""
            work = ctx.deps
            team = [a.name for a in work.catalog.team()]
            if agent != models.COORDINATOR and agent not in team:
                raise ModelRetry(f'`agent` must be "{models.COORDINATOR}" or one of: {", ".join(team) or "(none)"}')
            if work.runs >= MAX_RUNS:
                return 'You have run enough agents for now. Decide with what you know.'
            work.runs += 1
            await work.note('run', f'Asking "{agent}": {shorten(message)}')
            trace = Trace()
            said: dict[str, list[str]] = {}

            def record(event: events.Event) -> None:
                trace.add(event)
                if isinstance(event, events.TextDelta) and event.visible:
                    said.setdefault(event.invocation, [event.agent]).append(event.text)

            problem = ''
            try:
                await asyncio.wait_for(
                    self.team.run(
                        message,
                        history=[],
                        catalog=work.catalog,
                        settings=work.settings,
                        emit=record,
                        target=agent,
                        read_only=True,
                    ),
                    RUN_TIMEOUT,
                )
            except TimeoutError:
                problem = f'It took longer than {RUN_TIMEOUT} seconds.'
            except Exception as error:  # What fails is something to learn, not a reason to stop.
                problem = f'The run failed: {error}'
            reply = '\n\n'.join(f'[{name}] {"".join(text)}' for name, *text in said.values())
            if problem:
                await work.note('run', f'"{agent}" did not finish: {problem}', reply)
                return f'{problem}\n{transcript(trace.entries(), reply)}'
            await work.note('run', f'"{agent}" answered.', reply)
            return transcript(trace.entries(), reply)

        return run_agent


LABEL = {
    models.Kind.AGENT: 'agent',
    models.Kind.SKILL: 'skill',
    models.Kind.TOOL: 'tool',
    models.Kind.MCP: 'MCP server',
}


def describe(request: models.CreationRequest, catalog: models.Catalog, settings: models.AppSettings) -> str:
    """Everything the assistant knows when it starts a step."""
    parts = [
        f'The request:\n{request.text}',
        f"The coordinator's instructions:\n{settings.coordinator_instructions}",
        f'The team (agents with the skills and tools they use):\n{describe_team(catalog)}',
    ]
    for label, of in (('Skills', models.Kind.SKILL), ('Tools', models.Kind.TOOL), ('MCP servers', models.Kind.MCP)):
        listing = '\n'.join(f'- {i.name}: {i.description}' + ' (off)' * (not i.enabled) for i in catalog.all(of))
        parts.append(f'{label} that exist:\n{listing or "(none)"}')
    if request.answered:
        parts.append('Your earlier questions and the answers:\n' + '\n'.join(qa(q) for q in request.answered))
    if request.plan:
        parts.append(f'Your plan so far:\n{request.plan.model_dump_json(exclude={"questions"}, indent=2)}')
    if request.draft and request.plan:
        parts.append(f'The current draft ({LABEL[request.plan.kind]}):\n{json.dumps(request.draft, indent=2)}')
    if request.reviews:
        *earlier, latest = request.reviews
        parts += [f'An earlier review, already taken care of: {r.feedback}' for r in earlier]
        review = f'The requester tried the current draft and says: {latest.feedback}'
        if latest.tried:
            review += f'\n\nWhat they tried:\n{latest.tried}'
        parts.append(review)
    return '\n\n'.join(parts)


def qa(question: models.Question) -> str:
    return f'Q: {question.question}\nA: {question.answer}'


def transcript(trace: list[dict[str, Any]], reply: str) -> str:
    lines = []
    for run in trace:
        head = f'- {run["agent"]} ({run["status"]})'
        if run['task']:
            head += f', asked: {run["task"]}'
        if run['skills']:
            head += f', following skills: {", ".join(run["skills"])}'
        lines.append(head)
        for call in run['calls']:
            outcome = 'ok' if call['ok'] else 'error'
            lines.append(f'    called {call["tool"]}({call["args"]}) -> {outcome}: {str(call["result"])[:SHOWN]}')
        if run['output']:
            lines.append(f'    wrote for the coordinator: {run["output"][:SHOWN]}')
        if run.get('error'):
            lines.append(f'    failed: {run["error"]}')
    lines.append(f'\nThe answer shown to the user:\n{reply or "(nothing)"}')
    return '\n'.join(lines)


def shorten(text: str, length: int = 60) -> str:
    text = ' '.join(text.split())
    return text if len(text) <= length else text[: length - 1] + '…'
