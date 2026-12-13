"""Draft with AI and try drafts. Nothing here writes to the database."""

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Any, Literal

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ...application.catalog import mask
from ...domain.errors import DomainError
from ...domain.models import ChatMessage, Kind
from ...domain.ports import ToolRun
from .. import agui
from ..deps import Injected

log = logging.getLogger(__name__)
router = APIRouter(prefix='/api/studio')


class DraftRequest(BaseModel):
    kind: Kind
    wish: str = Field(min_length=1, max_length=5_000)
    current: dict[str, Any] | None = None


class TestRequest(BaseModel):
    kind: Kind
    draft: dict[str, Any]
    message: str = Field(min_length=1, max_length=20_000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=100)
    via: Literal['direct', 'team'] = 'direct'
    agent: str | None = None  # Which agent tries a draft skill, tool or server.


class ToolRequest(BaseModel):
    draft: dict[str, Any]
    args: dict[str, Any] = Field(default_factory=dict)


class McpCallRequest(ToolRequest):
    tool: str


@router.post('/draft')
async def draft(request: DraftRequest, services: Injected) -> StreamingResponse:
    """Server-sent events: `partial` while writing, then `draft` or `error`."""
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def work() -> None:
        try:
            item = await services.studio.draft(
                request.kind,
                request.wish,
                request.current,
                lambda fields: queue.put_nowait({'type': 'partial', 'fields': fields}),
            )
            queue.put_nowait({'type': 'draft', 'item': mask(item)})
        except Exception as error:
            if not isinstance(error, DomainError):
                log.exception('Drafting failed')
            queue.put_nowait({'type': 'error', 'message': str(error)})
        finally:
            queue.put_nowait(None)

    async def stream() -> AsyncIterator[str]:
        task = asyncio.create_task(work())
        try:
            while (event := await queue.get()) is not None:
                yield f'data: {json.dumps(event)}\n\n'
        finally:
            task.cancel()

    return StreamingResponse(stream(), media_type='text/event-stream')


@router.post('/test')
async def test(request: TestRequest, services: Injected) -> StreamingResponse:
    """Chat with a draft, as AG-UI events."""
    run_id = uuid.uuid4().hex
    events = agui.stream(
        'studio',
        run_id,
        lambda emit: services.studio.try_draft(
            request.kind,
            request.draft,
            request.message,
            request.history,
            emit,
            via=request.via,
            agent=request.agent,
        ),
    )
    return StreamingResponse(events, media_type='text/event-stream')


@router.post('/tool-run')
async def run_tool(request: ToolRequest, services: Injected) -> ToolRun:
    return await services.studio.run_tool(request.draft, request.args)


@router.post('/mcp/tools')
async def mcp_tools(request: ToolRequest, services: Injected) -> list[dict[str, Any]]:
    return await services.studio.list_mcp_tools(request.draft)


@router.post('/mcp/call')
async def mcp_call(request: McpCallRequest, services: Injected) -> Any:
    return await services.studio.call_mcp_tool(request.draft, request.tool, request.args)
