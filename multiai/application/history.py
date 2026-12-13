"""Stored messages in the shape the model expects."""

from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, UserPromptPart

from ..domain import models


def as_history(messages: list[models.ChatMessage], summary: str = '') -> list[ModelMessage]:
    """The text that was said, in the shape the model expects. Several replies to one message are merged.

    `summary` stands for what was said before `messages`.
    """
    turns: list[tuple[str, str]] = []
    for m in messages:
        named = m.role == 'assistant' and m.agent and m.agent != models.COORDINATOR
        text = f'[{m.agent}]\n{m.content}' if named else m.content
        if turns and turns[-1][0] == m.role == 'assistant':
            turns[-1] = (m.role, f'{turns[-1][1]}\n\n{text}')
        else:
            turns.append((m.role, text))
    if summary:
        turns.insert(0, ('user', f'Summary of the earlier conversation:\n{summary}'))
    return [
        ModelRequest(parts=[UserPromptPart(text)]) if role == 'user' else ModelResponse(parts=[TextPart(text)])
        for role, text in turns
    ]
