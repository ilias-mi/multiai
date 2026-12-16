"""What the application needs from the outside world. Infrastructure implements these."""

from contextlib import AbstractAsyncContextManager
from typing import Any, Protocol

from pydantic import BaseModel
from pydantic_ai.models import Model
from pydantic_ai.toolsets import AbstractToolset

from .models import AppSettings, Catalog, ChatMessage, Conversation, CreationRequest, Kind, McpServer, Named, Tool


class CatalogRepository(Protocol):
    async def snapshot(self) -> Catalog: ...
    async def save(self, kind: Kind, item: Named) -> None: ...
    async def delete(self, kind: Kind, name: str) -> bool: ...


class SettingsRepository(Protocol):
    async def get(self) -> AppSettings: ...
    async def save(self, settings: AppSettings) -> None: ...


class ConversationRepository(Protocol):
    async def recent(self) -> list[Conversation]:
        """Newest first, without their messages."""
        ...

    async def get(self, id: str) -> Conversation | None: ...
    async def append(self, id: str, messages: list[ChatMessage]) -> None:
        """Add messages, creating the conversation (titled after the first message) if needed."""

    async def move(self, id: str, folder: str) -> bool:
        """Put a conversation in a folder, or take it out with an empty name. Its date stays."""
        ...

    async def compact(self, id: str, summary: str, summarized: int) -> None:
        """Remember a summary of the first `summarized` messages. They stay stored. Its date stays."""

    async def delete(self, id: str) -> bool: ...
    async def delete_all(self) -> None: ...


class RequestRepository(Protocol):
    async def get(self, id: str) -> CreationRequest | None: ...
    async def save(self, request: CreationRequest) -> None: ...
    async def of(self, requester: str) -> list[CreationRequest]:
        """Newest first."""
        ...

    async def active(self) -> list[CreationRequest]:
        """Those a builder was working on or waiting for, e.g. when the app stopped."""
        ...


class ModelProvider(Protocol):
    def model(self, name: str, effort: str) -> Model: ...


class ToolsetFactory(Protocol):
    """Turns the things of one agent reference (`tools`, `mcp_servers`, ...) into a live toolset."""

    reference: str

    def open(self, item: Any, *, read_only: bool = False) -> AbstractAsyncContextManager[AbstractToolset[Any]]:
        """With `read_only`, only the tools that cannot change anything."""
        ...


class ToolRun(BaseModel):
    ok: bool
    output: Any = None
    error: str | None = None
    logs: str = ''
    duration_ms: int = 0


class ToolSandbox(Protocol):
    def check(self, tool: Tool) -> str | None:
        """Return why the code cannot run, or None."""

    async def run(self, tool: Tool, args: dict[str, Any], *, network: bool = True) -> ToolRun: ...


class McpInspector(Protocol):
    async def list_tools(self, server: McpServer) -> list[dict[str, Any]]: ...
    async def call(self, server: McpServer, tool: str, args: dict[str, Any]) -> Any: ...
