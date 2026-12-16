"""MCP servers, over Streamable HTTP or stdio."""

import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastmcp.client.transports import StdioTransport, StreamableHttpTransport
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.toolsets import AbstractToolset

from ...domain.errors import DomainError
from ...domain.models import McpServer

CONNECT_SECONDS = 20
REFERENCE = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)\}')


def expand(value: str) -> str:
    """Replace `${VAR}` with the environment variable, so secrets need not be stored."""

    def lookup(match: re.Match[str]) -> str:
        if (found := os.environ.get(match[1])) is None:
            raise DomainError(f'Environment variable {match[1]} is not set')
        return found

    return REFERENCE.sub(lookup, value)


class McpConnector:
    reference = 'mcp_servers'

    def __init__(self, *, allow_stdio: bool):
        self.allow_stdio = allow_stdio

    def _toolset(self, server: McpServer) -> MCPToolset[Any]:
        if server.transport == 'http':
            headers = {k: expand(v) for k, v in server.headers.items()}
            transport: Any = StreamableHttpTransport(expand(server.url), headers=headers)
        elif self.allow_stdio:
            # Without `env`, the child gets a minimal environment rather than all of ours.
            env = {k: expand(v) for k, v in server.env.items()} or None
            transport = StdioTransport(server.command, [expand(a) for a in server.args], env=env, keep_alive=False)
        else:
            raise DomainError('Stdio MCP servers are switched off')
        return MCPToolset(transport, id=server.name, init_timeout=CONNECT_SECONDS, read_timeout=60)

    @asynccontextmanager
    async def open(self, item: McpServer, *, read_only: bool = False) -> AsyncIterator[AbstractToolset[Any]]:
        async with self._toolset(item) as toolset:
            shown: AbstractToolset[Any] = toolset
            if read_only:  # Only the tools the server declares read-only (MCP `readOnlyHint`).
                shown = toolset.filtered(lambda _, tool: bool(tool.annotations and tool.annotations.read_only))
            yield shown.prefixed(item.name)  # Two servers may offer tools with the same name.

    async def list_tools(self, server: McpServer) -> list[dict[str, Any]]:
        async with self._toolset(server) as toolset:
            return [
                {'name': t.name, 'description': t.description or '', 'parameters': t.input_schema}
                for t in await toolset.list_tools()
            ]

    async def call(self, server: McpServer, tool: str, args: dict[str, Any]) -> Any:
        async with self._toolset(server) as toolset:
            return await toolset.direct_call_tool(tool, args)
