"""The things the app is about. No framework or storage code belongs here."""

from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

NAME_PATTERN = r'^[a-z][a-z0-9-]{1,39}$'
COORDINATOR = 'coordinator'
COMPACTION = 'compaction'
RESERVED_AGENT_NAMES = (COORDINATOR, COMPACTION)  # The app runs these itself, and the UI tells them apart by name.


class Named(BaseModel):
    name: str = Field(pattern=NAME_PATTERN, description='Short kebab-case identifier.')
    description: str = Field(min_length=1, max_length=300, description='One line saying when to use it.')
    enabled: bool = True


class Skill(Named):
    instructions: str = Field(min_length=1, max_length=20_000, description='Markdown instructions.')
    load_on_demand: bool = Field(
        default=False, description='For long, rarely needed skills: the agent reads them only when it asks.'
    )


class Agent(Named):
    instructions: str = Field(min_length=1, max_length=20_000, description='Markdown instructions.')
    model: str | None = Field(default=None, description='Leave empty to use the default model.')
    show_in_chat: bool = Field(default=False, description='Reply in the chat, not only to the coordinator.')
    skills: list[str] = Field(default_factory=list, description='Names of existing skills.')
    tools: list[str] = Field(default_factory=list, description='Names of existing tools.')
    mcp_servers: list[str] = Field(default_factory=list, description='Names of existing MCP servers.')


class Tool(Named):
    """A Python function that runs in a sandbox."""

    code: str = Field(
        min_length=1,
        max_length=20_000,
        description=(
            'Python defining `async def main(...)`, whose keyword arguments match `parameters`, returning '
            'text or JSON-compatible data.'
        ),
    )
    parameters: dict[str, Any] = Field(
        default_factory=lambda: {'type': 'object', 'properties': {}},
        description='JSON schema (type "object") of the arguments of `main`.',
    )
    allowed_hosts: list[str] = Field(default_factory=list, description='Host names the code may make requests to.')
    test_args: dict[str, Any] = Field(default_factory=dict, description='Example arguments for trying the tool.')

    @model_validator(mode='after')
    def _object_schema(self) -> 'Tool':
        if self.parameters.get('type') != 'object':
            raise ValueError('parameters must be a JSON schema of type "object"')
        return self


class McpServer(Named):
    transport: Literal['http', 'stdio'] = 'http'
    url: str = ''
    command: str = ''
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode='after')
    def _has_target(self) -> 'McpServer':
        if self.transport == 'http' and not self.url.startswith(('http://', 'https://')):
            raise ValueError('An HTTP server needs a URL starting with http:// or https://')
        if self.transport == 'stdio' and not self.command:
            raise ValueError('A stdio server needs a command')
        return self


class Kind(StrEnum):
    AGENT = 'agents'
    SKILL = 'skills'
    TOOL = 'tools'
    MCP = 'mcp'


MODEL_OF: dict[Kind, type[Named]] = {Kind.AGENT: Agent, Kind.SKILL: Skill, Kind.TOOL: Tool, Kind.MCP: McpServer}

# Which catalog entries an agent refers to: agent field -> kind.
AGENT_REFERENCES: dict[str, Kind] = {'skills': Kind.SKILL, 'tools': Kind.TOOL, 'mcp_servers': Kind.MCP}


@dataclass(frozen=True)
class Catalog:
    """A snapshot of everything configurable, taken once per request."""

    items: dict[Kind, dict[str, Named]] = field(default_factory=lambda: {k: {} for k in Kind})

    def all(self, kind: Kind) -> list[Any]:
        return list(self.items[kind].values())

    def get(self, kind: Kind, name: str) -> Any | None:
        return self.items[kind].get(name)

    def used_by(self, agent: Agent, reference: str) -> list[Any]:
        """The enabled skills, tools or servers an agent refers to."""
        kind = AGENT_REFERENCES[reference]
        found = (self.get(kind, name) for name in getattr(agent, reference))
        return [item for item in found if item is not None and item.enabled]

    def team(self) -> list[Agent]:
        return [a for a in self.all(Kind.AGENT) if a.enabled]

    def with_item(self, kind: Kind, item: Named) -> 'Catalog':
        """A copy that also contains `item`, used to try drafts without saving them."""
        return replace(self, items={**self.items, kind: {**self.items[kind], item.name: item}})


DEFAULT_COORDINATOR_INSTRUCTIONS = """You are the coordinator of a team of agents and you own the answer.
Delegate work that matches an agent's description, skills or tools with `delegate`. Give independent parts in one
call so they run in parallel; call again if one part needs another's result. Each task must be self-contained,
because agents cannot see the conversation. Then write one final answer from their results. Do not mention the
delegation unless asked. Answer directly for greetings, questions about the team, or when no agent fits."""


class AppSettings(BaseModel):
    coordinator_instructions: str = Field(default=DEFAULT_COORDINATOR_INSTRUCTIONS, min_length=1, max_length=20_000)
    model: str = Field(default='claude-haiku-5-5', pattern=r'^claude-[a-z0-9-]+$')
    effort: Literal['low', 'medium', 'high'] = 'low'


class ChatMessage(BaseModel):
    role: Literal['user', 'assistant']
    agent: str | None = None
    content: str
    # On user messages: what the team did to answer it.
    trace: list[dict[str, Any]] = Field(default_factory=list)


class Conversation(BaseModel):
    id: str
    title: str
    updated_at: datetime
    folder: str = ''  # Empty: not in a folder. A folder exists as long as a conversation is in it.
    messages: list[ChatMessage] = Field(default_factory=list)
    # After compaction, the model gets `summary` in place of the first `summarized` messages.
    summary: str = ''
    summarized: int = 0
