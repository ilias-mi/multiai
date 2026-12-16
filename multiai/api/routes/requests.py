"""Creation requests: ask the Studio assistant for something new, answer its questions, try it, review or save it."""

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ...domain.models import CreationRequest
from ..deps import Injected, User

router = APIRouter(prefix='/api/requests')

KEEP_ALIVE = 15  # Seconds. Proxies close streams that stay silent for too long.


class NewRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5_000)


class Answers(BaseModel):
    answers: list[str] = Field(max_length=10)


class ReviewRequest(BaseModel):
    feedback: str = Field(min_length=1, max_length=5_000)
    tried: str = Field(default='', max_length=200_000)  # The test conversation; the service keeps its end.


@router.get('')
async def mine(user: User, services: Injected) -> list[CreationRequest]:
    return await services.requests.mine(user)


@router.post('')
async def submit(request: NewRequest, user: User, services: Injected) -> CreationRequest:
    return await services.requests.submit(user, request.text)


@router.get('/events')
async def events(user: User, services: Injected) -> StreamingResponse:
    """Server-sent events: each of your requests whenever it changes."""

    async def stream() -> AsyncIterator[str]:
        async for request in services.requests.updates(user, KEEP_ALIVE):
            yield ': still here\n\n' if request is None else f'data: {json.dumps(request.model_dump(mode="json"))}\n\n'

    return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache'})


@router.get('/{id}')
async def get(id: str, user: User, services: Injected) -> CreationRequest:
    return await services.requests.get(user, id)


@router.post('/{id}/answers')
async def answer(id: str, request: Answers, user: User, services: Injected) -> CreationRequest:
    return await services.requests.answer(user, id, request.answers)


@router.post('/{id}/review')
async def review(id: str, request: ReviewRequest, user: User, services: Injected) -> CreationRequest:
    return await services.requests.review(user, id, request.feedback, request.tried)


@router.post('/{id}/retry')
async def retry(id: str, user: User, services: Injected) -> CreationRequest:
    return await services.requests.retry(user, id)


@router.post('/{id}/save')
async def save(id: str, user: User, services: Injected) -> CreationRequest:
    return await services.requests.save(user, id)


@router.post('/{id}/cancel')
async def cancel(id: str, user: User, services: Injected) -> CreationRequest:
    return await services.requests.cancel(user, id)
