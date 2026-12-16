"""Creation requests: someone asks for something new, and the Studio assistant works on it in the background.

The assistant plans it and settles what it can itself, asks the requester the rest, and writes it. The requester tries
it and either saves it or reviews it, which the assistant works into the plan and the next draft. Every step is told
as it happens, and requests are saved after each one, so a restart continues them.
"""

import asyncio
import logging
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from ..domain import models
from ..domain.errors import Invalid, NotFound
from ..domain.models import CreationRequest, RequestStatus, Step
from ..domain.ports import RequestRepository
from .assistant import StudioAssistant
from .catalog import CatalogService

log = logging.getLogger(__name__)

PARALLEL = 2  # Requests worked on at the same time; the others wait in the queue.
MAX_TEXT = 5_000
MAX_TRIED = 20_000  # Characters of the requester's test conversation that go with a review.


class RequestService:
    def __init__(self, repository: RequestRepository, assistant: StudioAssistant, catalog: CatalogService):
        self.repository, self.assistant, self.catalog = repository, assistant, catalog
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._listeners: defaultdict[str, set[asyncio.Queue[CreationRequest]]] = defaultdict(set)
        self._slots = asyncio.Semaphore(PARALLEL)

    async def resume(self) -> None:
        """Continue what was being worked on when the app stopped."""
        for request in await self.repository.active():
            await self._start(request, 'request', 'Picked up again after a restart.')

    async def close(self) -> None:
        """Stop working without changing any status, so that `resume` continues."""
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # What the requester can do.

    async def submit(self, requester: str, text: str) -> CreationRequest:
        text = text.strip()
        if not text or len(text) > MAX_TEXT:
            raise Invalid(f'A request must have 1 to {MAX_TEXT} characters')
        now = datetime.now(UTC)
        request = CreationRequest(id=uuid.uuid4().hex, requester=requester, text=text, created_at=now, updated_at=now)
        await self._start(request, 'request', 'Request received.')
        return request

    async def mine(self, requester: str) -> list[CreationRequest]:
        return await self.repository.of(requester)

    async def get(self, requester: str, id: str) -> CreationRequest:
        request = await self.repository.get(id)
        if request is None or request.requester != requester:
            raise NotFound('There is no such request')
        return request

    async def answer(self, requester: str, id: str, answers: list[str]) -> CreationRequest:
        request = await self._expect(requester, id, RequestStatus.NEEDS_INPUT)
        assert request.plan
        questions = request.plan.questions
        answers = [a.strip() for a in answers]
        if len(answers) != len(questions) or not all(answers) or any(len(a) > MAX_TEXT for a in answers):
            raise Invalid('Answer every question')
        for question, answer in zip(questions, answers, strict=True):
            question.answer = answer
        request.answered += questions
        request.plan.questions = []
        detail = '\n'.join(f'{q.question} {q.answer}' for q in questions)
        await self._start(request, 'answer', 'Thanks for the answers. Continuing with them.', detail)
        return request

    async def review(self, requester: str, id: str, feedback: str, tried: str = '') -> CreationRequest:
        """Say what should be different about the draft, after trying it."""
        request = await self._expect(requester, id, RequestStatus.READY)
        feedback = feedback.strip()
        if not feedback or len(feedback) > MAX_TEXT:
            raise Invalid(f'Say what should change, in 1 to {MAX_TEXT} characters')
        request.reviews.append(models.Review(feedback=feedback, tried=tried[-MAX_TRIED:]))
        await self._start(request, 'review', f'Your review: {feedback}')
        return request

    async def retry(self, requester: str, id: str) -> CreationRequest:
        request = await self._expect(requester, id, RequestStatus.FAILED)
        await self._start(request, 'request', 'Trying again.')
        return request

    async def save(self, requester: str, id: str) -> CreationRequest:
        """Add the draft to the team. A skill also goes to the agent it was made for."""
        request = await self._expect(requester, id, RequestStatus.READY)
        assert request.draft and request.plan
        kind, catalog = request.plan.kind, await self.catalog.snapshot()
        name = request.draft['name']
        if catalog.get(kind, name):
            raise Invalid(f'Meanwhile, something else was saved as "{name}". Ask for another name in a review.')
        await self.catalog.save(kind, request.draft)
        message = f'Saved as "{name}".'
        if kind == models.Kind.SKILL and request.plan.agent:
            if agent := catalog.get(models.Kind.AGENT, request.plan.agent):
                await self.catalog.save(models.Kind.AGENT, {**agent.model_dump(), 'skills': [*agent.skills, name]})
                message += f' The agent "{agent.name}" follows it from now on.'
            else:
                message += f' The agent "{request.plan.agent}" no longer exists, so no agent uses it yet.'
        request.status, request.saved = RequestStatus.SAVED, name
        await self._note(request, 'save', message)
        return request

    async def cancel(self, requester: str, id: str) -> CreationRequest:
        request = await self.get(requester, id)
        if request.status in (RequestStatus.SAVED, RequestStatus.CANCELLED):
            raise Invalid(f'It is already {request.status.value}')
        if task := self._tasks.pop(id, None):
            task.cancel()
        request.status = RequestStatus.CANCELLED
        await self._note(request, 'request', 'Cancelled.')
        return request

    async def updates(self, requester: str, idle: float) -> AsyncIterator[CreationRequest | None]:
        """Each change to the requester's requests as it happens, and None after `idle` seconds without one."""
        queue: asyncio.Queue[CreationRequest] = asyncio.Queue()
        self._listeners[requester].add(queue)
        try:
            while True:
                try:
                    yield await asyncio.wait_for(queue.get(), idle)
                except TimeoutError:
                    yield None
        finally:
            self._listeners[requester].discard(queue)
            if not self._listeners[requester]:
                del self._listeners[requester]

    # The work, in the background.

    async def _expect(self, requester: str, id: str, *statuses: RequestStatus) -> CreationRequest:
        request = await self.get(requester, id)
        if request.status not in statuses:
            raise Invalid(f'Not possible while it is {request.status.value.replace("_", " ")}')
        return request

    async def _start(self, request: CreationRequest, step: Step, message: str, detail: str = '') -> None:
        request.status = RequestStatus.QUEUED
        await self._note(request, step, message, detail)
        self._tasks[request.id] = asyncio.create_task(self._work(request))

    async def _work(self, request: CreationRequest) -> None:
        try:
            async with self._slots:
                request.status = RequestStatus.WORKING
                await self._advance(request)
        except asyncio.CancelledError:
            raise  # Cancelled by the requester, who saved that, or by shutdown, after which it resumes.
        except Exception as error:
            log.exception('Request %s failed', request.id)
            request.status = RequestStatus.FAILED
            await self._note(request, 'error', f'Something went wrong: {error}. You can try again.')
        finally:
            if self._tasks.get(request.id) is asyncio.current_task():
                del self._tasks[request.id]

    async def _advance(self, request: CreationRequest) -> None:
        """Plan with everything known so far; then ask the requester, or write it for them to try."""

        async def note(step: Step, message: str, detail: str = '') -> None:
            await self._note(request, step, message, detail)

        start = 'Reading your request and looking at what the team can do…'
        await note('plan', start if request.plan is None else 'Working that into the plan…')
        plan = await self.assistant.plan(request, note)
        if request.plan and plan.kind != request.plan.kind:
            request.draft = None  # The other kind is written from scratch.
        request.plan = plan
        if plan.questions:
            request.rounds += 1
            request.status = RequestStatus.NEEDS_INPUT
            count = len(plan.questions)
            await note('question', f'{count} question{"s" * (count > 1)} for you, so that it comes out right.')
            return

        await note('plan', describe(plan))
        await note('write', 'Writing it…' if request.draft is None else 'Changing the draft…')
        item = await self.assistant.write(request)
        request.draft, request.rounds = item.model_dump(), 0
        request.status = RequestStatus.READY
        await note('write', f'"{item.name}" is ready: try it, then save it or tell me what to change.')

    async def _note(self, request: CreationRequest, step: Step, message: str, detail: str = '') -> None:
        """Record a step, save, and tell whoever is watching."""
        now = datetime.now(UTC)
        request.log.append(models.Progress(at=now, step=step, message=message, detail=detail))
        request.updated_at = now
        await self.repository.save(request)
        for queue in self._listeners.get(request.requester, ()):
            queue.put_nowait(request.model_copy(deep=True))


def describe(plan: models.Plan) -> str:
    if plan.kind == models.Kind.AGENT:
        return f'Plan ready: a new agent. {plan.summary}'
    agent = f' for the agent "{plan.agent}"' if plan.agent else ' (no agent of the team fits, so it is tried alone)'
    return f'Plan ready: a skill{agent}. {plan.summary}'
