"""Chat over AG-UI, and stored conversations."""

from ag_ui.core import RunAgentInput
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ...domain.models import COORDINATOR, Conversation
from .. import agui
from ..deps import Injected

router = APIRouter(prefix='/api')


@router.post('/agui')
async def run(request: RunAgentInput, services: Injected) -> StreamingResponse:
    """One turn. `threadId` is the conversation; only the last user message is read, history is stored here."""
    last = request.messages[-1] if request.messages else None
    if last is None or last.role != 'user' or not isinstance(last.content, str):
        raise HTTPException(422, 'The last message must be user text')
    if not 0 < len(request.thread_id) <= 64:
        raise HTTPException(422, 'threadId must have 1 to 64 characters')
    message = last.content
    target = (request.forwarded_props or {}).get('target') or COORDINATOR
    events = agui.stream(
        request.thread_id,
        request.run_id,
        lambda emit: services.chat.turn(request.thread_id, message, target, emit),
    )
    return StreamingResponse(events, media_type='text/event-stream')


@router.get('/conversations')
async def conversations(services: Injected) -> list[Conversation]:
    return await services.chat.recent()


@router.get('/conversations/{id}')
async def conversation(id: str, services: Injected) -> Conversation:
    if found := await services.chat.get(id):
        return found
    raise HTTPException(404, 'No such conversation')


class FolderRequest(BaseModel):
    folder: str  # Empty takes it out of its folder.


@router.put('/conversations/{id}/folder', status_code=204)
async def move_conversation(id: str, request: FolderRequest, services: Injected) -> None:
    if not await services.chat.move(id, request.folder):
        raise HTTPException(404, 'No such conversation')


@router.delete('/conversations', status_code=204)
async def delete_all_conversations(services: Injected) -> None:
    await services.chat.delete_all()


@router.delete('/conversations/{id}', status_code=204)
async def delete_conversation(id: str, services: Injected) -> None:
    if not await services.chat.delete(id):
        raise HTTPException(404, 'No such conversation')
