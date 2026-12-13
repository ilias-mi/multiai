"""Keep a long chat within reach of the model: past a size, the older messages are replaced by a summary.

Only what the model is sent changes. Every message stays stored and visible.
"""

import logging
import uuid

from pydantic_ai import Agent

from ..domain import events, models
from ..domain.ports import ModelProvider
from .runner import run_agent

log = logging.getLogger(__name__)

INSTRUCTIONS = (
    'Summarize this chat so that it can continue without the original messages. Keep facts, names, numbers, '
    'decisions, what the user asked for and prefers, and what is still open. Write the summary only.'
)


def estimate_tokens(text: str) -> int:
    """About four characters make a token. Counting exactly would need a request per turn."""
    return len(text) // 4


def size(summary: str, messages: list[models.ChatMessage]) -> int:
    return estimate_tokens(summary) + sum(estimate_tokens(m.content) for m in messages)


def split(messages: list[models.ChatMessage], keep: int) -> int:
    """Where the part that stays word for word begins: a user message, with at most `keep` tokens from there on."""
    cut, kept = len(messages), 0
    for index in range(len(messages) - 1, -1, -1):
        kept += estimate_tokens(messages[index].content)
        if kept > keep:
            break
        if messages[index].role == 'user':
            cut = index
    return cut


class Compactor:
    def __init__(self, provider: ModelProvider, after_tokens: int):
        self.provider, self.after_tokens = provider, after_tokens

    async def compact(
        self, conversation: models.Conversation, message: str, settings: models.AppSettings, emit: events.Emit
    ) -> tuple[str, int] | None:
        """A new summary and how many messages it covers, or None when the chat is still small enough."""
        fresh = conversation.messages[conversation.summarized :]
        if size(conversation.summary, fresh) + estimate_tokens(message) <= self.after_tokens:
            return None
        cut = split(fresh, self.after_tokens // 10)
        if not cut:
            return None

        transcript = '\n\n'.join(f'{m.agent or m.role}: {m.content}' for m in fresh[:cut])
        if conversation.summary:
            transcript = f'Summary of what came before:\n{conversation.summary}\n\n{transcript}'

        summarizer: Agent[None, str] = Agent(
            self.provider.model(settings.model, settings.effort), name=models.COMPACTION, instructions=INSTRUCTIONS
        )
        invocation = uuid.uuid4().hex
        emit(events.AgentStarted(invocation, models.COMPACTION, False, 'Summarizing the earlier conversation'))
        try:
            summary = await run_agent(
                summarizer,
                transcript,
                invocation=invocation,
                visible=False,
                # The summary is not an answer, so it is not streamed anywhere.
                emit=lambda event: None if isinstance(event, events.TextDelta) else emit(event),
            )
            if not summary.strip():
                raise ValueError('The summary came back empty')
        except Exception as error:  # The chat still works with everything sent, so the turn goes on.
            log.exception('Compaction failed')
            emit(events.AgentFailed(invocation, models.COMPACTION, str(error)))
            return None
        emit(events.AgentFinished(invocation, models.COMPACTION))
        emit(events.Notice('Earlier messages were summarized to save space. They are all still shown here.'))
        return summary, conversation.summarized + cut
