"""User-written Python tools, executed by Monty: no files, no environment, no processes.

The only way out is `http_get`, and only to the hosts the tool declares.
"""

import asyncio
import ipaddress
import json
import logging
import socket
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlsplit

import httpx2
import pydantic_monty
from pydantic_ai import Tool as PydanticTool
from pydantic_ai.exceptions import ModelRetry
from pydantic_ai.toolsets import FunctionToolset

from ...domain.models import Tool
from ...domain.ports import ToolRun

log = logging.getLogger(__name__)

LIMITS: pydantic_monty.ResourceLimits = {'max_turn_duration_secs': 5, 'max_memory': 50_000_000}
TOTAL_SECONDS = 30
MAX_BODY = 200_000
MAX_LOGS = 4_000


async def _is_private(host: str) -> bool:
    try:
        addresses = await asyncio.get_running_loop().getaddrinfo(host, None)
    except socket.gaierror:
        return False  # Unresolvable here (e.g. behind a proxy): the request itself will decide.
    return any(not ipaddress.ip_address(str(a[4][0]).split('%')[0]).is_global for a in addresses)


def _http_get(tool: Tool, network: bool):
    async def http_get(url: str, params: dict[str, Any] | None = None) -> str:
        parts = urlsplit(url)
        if parts.scheme not in ('http', 'https') or parts.hostname not in tool.allowed_hosts:
            raise PermissionError(f'{parts.hostname!r} is not in allowed_hosts')
        if not network:
            raise PermissionError('Network access is off')
        if await _is_private(parts.hostname):
            raise PermissionError(f'{parts.hostname!r} is a local address')
        # No redirects: they could lead to a host that was never approved.
        async with httpx2.AsyncClient(timeout=15, follow_redirects=False) as client:
            async with client.stream('GET', url, params=params) as response:
                response.raise_for_status()
                if response.is_redirect:
                    raise PermissionError(f'Redirect to {response.headers.get("location")} not followed')
                body = b''
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BODY:
                        raise ValueError(f'Response larger than {MAX_BODY} bytes')
        return body.decode(response.encoding or 'utf-8', errors='replace')

    return http_get


def _program(tool: Tool) -> str:
    return f'{tool.code}\n\nawait main(**tool_args)\n'


class MontySandbox:
    """Owns the pool of sandbox processes; use as an async context manager for its lifetime."""

    async def __aenter__(self) -> 'MontySandbox':
        self._pool = pydantic_monty.AsyncMonty()
        await self._pool.__aenter__()
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self._pool.__aexit__(*args)

    def check(self, tool: Tool) -> str | None:
        if 'async def main(' not in tool.code:
            return 'it must define `async def main(...)`'
        try:
            compile(tool.code, 'tool.py', 'exec')  # Only parses; nothing is executed.
        except SyntaxError as error:
            return f'line {error.lineno}: {error.msg}'
        return None

    async def run(self, tool: Tool, args: dict[str, Any], *, network: bool = True) -> ToolRun:
        logs: list[str] = []
        started = time.perf_counter()
        result = ToolRun(ok=False)
        try:
            async with asyncio.timeout(TOTAL_SECONDS):
                async with self._pool.checkout(limits=LIMITS) as session:
                    output = await session.feed_run(
                        _program(tool),
                        inputs={'tool_args': args},
                        external_lookup={'http_get': _http_get(tool, network)},
                        print_callback=lambda _, text: logs.append(text),
                    )
            json.dumps(output)
            result = ToolRun(ok=True, output=output)
        except (pydantic_monty.MontyError, TypeError, ValueError, TimeoutError) as error:
            result.error = str(error) or type(error).__name__
        result.logs = ''.join(logs)[:MAX_LOGS]
        result.duration_ms = int((time.perf_counter() - started) * 1000)
        log.info('Tool %s ran: ok=%s in %dms', tool.name, result.ok, result.duration_ms)
        return result


class PythonToolsetFactory:
    reference = 'tools'

    def __init__(self, sandbox: MontySandbox):
        self.sandbox = sandbox

    @asynccontextmanager
    async def open(self, item: Tool, *, read_only: bool = False) -> AsyncIterator[FunctionToolset[Any]]:
        # Always read-only: the code can only make GET requests, and has no files or processes.
        async def call(**args: Any) -> Any:
            result = await self.sandbox.run(item, args)
            if not result.ok:
                raise ModelRetry(f'{item.name} failed: {result.error}')
            return result.output

        yield FunctionToolset([PydanticTool.from_schema(call, item.name, item.description, item.parameters)])
