"""A Pydantic AI model backed by the official `claude` CLI, so a Claude subscription can drive the app.

The CLI is used purely as a text generator: all of its own tools, settings, hooks and MCP
servers are switched off. Pydantic AI keeps running the agent loop; tool calls are requested
by the model through a JSON schema and executed by Pydantic AI, not by Claude Code.
"""

import asyncio
import json
import os
import shutil
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    SystemPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import StreamedResponse
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import RequestUsage
from pydantic_core import from_json

IDLE_TIMEOUT_SECONDS = 120

TOOL_PROTOCOL = """
## Requesting actions
The actions listed below are not functions you can invoke yourself: invoking one by name fails
with "No such tool". To use one, give your structured response with its name and arguments in
the `tool_calls` array and leave `text` empty. The application then runs it, and the result
appears in the next turn of the transcript. When you are done, give your answer in `text` and
leave `tool_calls` empty. These are the only actions that exist.
"""


def render_transcript(messages: list[ModelMessage]) -> str:
    """Flatten the message history into the single prompt the CLI accepts."""
    turns: list[dict[str, Any]] = []
    for message in messages:
        for part in message.parts:
            if isinstance(part, UserPromptPart):
                turns.append({'role': 'user', 'content': str(part.content)})
            elif isinstance(part, SystemPromptPart):
                turns.append({'role': 'system', 'content': part.content})
            elif isinstance(part, TextPart):
                turns.append({'role': 'assistant', 'content': part.content})
            elif isinstance(part, ToolCallPart):
                turns.append({'role': 'tool_call', 'name': part.tool_name, 'arguments': part.args_as_dict()})
            elif isinstance(part, ToolReturnPart):
                turns.append({'role': 'tool_result', 'name': part.tool_name, 'content': part.model_response_str()})
            elif isinstance(part, RetryPromptPart):
                turns.append({'role': 'error', 'name': part.tool_name, 'content': part.model_response()})

    if len(turns) == 1 and turns[0]['role'] == 'user' and isinstance(messages[0], ModelRequest):
        return turns[0]['content']
    # JSON lines, so that text inside one turn cannot pose as another turn.
    lines = '\n'.join(json.dumps(turn, ensure_ascii=False) for turn in turns)
    return f'Conversation so far, one JSON object per line. Reply to the latest turn.\n{lines}'


def response_schema(tools: list[ToolDefinition], require_call: bool) -> dict[str, Any]:
    calls: dict[str, Any] = {
        'type': 'array',
        'items': {
            'type': 'object',
            'properties': {'name': {'enum': [t.name for t in tools]}, 'arguments': {'type': 'object'}},
            'required': ['name', 'arguments'],
        },
    }
    if require_call:
        calls['minItems'] = 1
    return {
        'type': 'object',
        'properties': {'text': {'type': 'string'}, 'tool_calls': calls},
        'required': ['text', 'tool_calls'],
    }


async def stream_cli(
    model: str, system: str, prompt: str, schema: dict[str, Any] | None, effort: str = 'low'
) -> AsyncIterator[tuple[str, Any]]:
    """Yield `('text', chunk)` or `('json', chunk)` while the model writes, then `('result', data)`."""
    executable = shutil.which('claude')
    if not executable:
        raise ModelAPIError(model, 'The `claude` CLI was not found. Install Claude Code, then run `claude` and /login.')

    # Without this, an API key in the environment would silently be billed instead of the subscription.
    env = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')}

    with tempfile.TemporaryDirectory(prefix='multiai-') as workdir, tempfile.TemporaryFile() as errors:
        system_file = Path(workdir, 'system.txt')
        system_file.write_text(system or 'You are a helpful assistant.', encoding='utf-8')  # noqa: ASYNC240
        args = [
            '--print',
            '--model', model,
            '--effort', effort,  # Long thinking is the main source of delay.
            '--system-prompt-file', str(system_file),
            '--output-format', 'stream-json',
            '--verbose',
            '--include-partial-messages',
            '--tools', '',
            '--safe-mode',
            '--setting-sources', '',
            '--strict-mcp-config',
            '--disable-slash-commands',
            '--no-session-persistence',
        ]  # fmt: skip
        if schema:
            args += ['--json-schema', json.dumps(schema)]

        process = await asyncio.create_subprocess_exec(
            executable,
            *args,
            cwd=workdir,
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=errors,
            limit=16 * 1024 * 1024,  # The final event is one long line.
        )
        try:
            assert process.stdin and process.stdout
            process.stdin.write(prompt.encode())
            process.stdin.close()
            json_block = None  # (message, index) of the first structured output block.
            message = 0
            while True:
                try:
                    line = await asyncio.wait_for(process.stdout.readline(), IDLE_TIMEOUT_SECONDS)
                except TimeoutError:
                    raise ModelAPIError(model, f'`claude` was silent for {IDLE_TIMEOUT_SECONDS}s.') from None
                if not line:
                    break
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if data.get('type') == 'result':
                    if data.get('is_error'):
                        raise ModelAPIError(model, f'`claude` error: {data.get("result") or data.get("subtype")}')
                    yield 'result', data
                    return
                if data.get('type') != 'stream_event':
                    continue
                event = data['event']
                if event['type'] == 'message_start':
                    message += 1
                elif event['type'] == 'content_block_start' and event['content_block']['type'] == 'tool_use':
                    json_block = json_block or (message, event['index'])
                elif event['type'] == 'content_block_delta':
                    delta = event['delta']
                    if delta['type'] == 'text_delta' and not schema:
                        yield 'text', delta['text']
                    elif delta['type'] == 'input_json_delta' and json_block == (message, event['index']):
                        yield 'json', delta['partial_json']

            await process.wait()
            errors.seek(0)
            detail = errors.read().decode(errors='replace').strip()[:500]
            raise ModelAPIError(model, f'`claude` failed (exit {process.returncode}): {detail}')
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()


def prepare(messages: list[ModelMessage], info: AgentInfo) -> tuple[str, str, dict[str, Any] | None, str | None]:
    """Return system prompt, user prompt, JSON schema, and the tool whose arguments the schema *is*."""
    tools = [*info.function_tools, *info.output_tools]
    system = info.instructions or ''
    schema, direct = None, None
    if len(tools) == 1 and not info.allow_text_output:
        # Only one thing to produce: no wrapper needed, so its arguments can stream.
        direct, schema = tools[0].name, tools[0].parameters_json_schema
    elif tools:
        listing = [
            {'name': t.name, 'description': t.description, 'arguments_schema': t.parameters_json_schema} for t in tools
        ]
        system += f'\n{TOOL_PROTOCOL}\n{json.dumps(listing, indent=1)}'
        schema = response_schema(tools, require_call=not info.allow_text_output)
    return system, render_transcript(messages), schema, direct


def token_usage(result: dict[str, Any]) -> RequestUsage:
    usage = result.get('usage', {})
    input_tokens = sum(
        usage.get(k, 0) for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens')
    )
    return RequestUsage(
        input_tokens=input_tokens,
        output_tokens=usage.get('output_tokens', 0),
        cache_read_tokens=usage.get('cache_read_input_tokens', 0),
        cache_write_tokens=usage.get('cache_creation_input_tokens', 0),
    )


class ClaudeCliModel(FunctionModel):
    """`FunctionModel` only estimates the tokens of a stream. This reports what the CLI counted."""

    reported: RequestUsage | None = None  # Of the latest stream. Requests of one model run one at a time.

    @asynccontextmanager
    async def request_stream(self, *args: Any, **kwargs: Any) -> AsyncIterator[StreamedResponse]:
        self.reported = None
        async with super().request_stream(*args, **kwargs) as response:
            items = response._iter  # type: ignore[attr-defined]

            async def then_report() -> AsyncIterator[Any]:
                async for item in items:
                    yield item
                if self.reported:
                    response._usage = self.reported

            response._iter = then_report()  # type: ignore[attr-defined]
            yield response


def claude_cli_model(model: str, effort: str = 'low') -> FunctionModel:
    async def request(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        system, prompt, schema, direct = prepare(messages, info)
        data: dict[str, Any] = {}
        async for kind, value in stream_cli(model, system, prompt, schema, effort):
            if kind == 'result':
                data = value

        parts: list[Any] = []
        if schema:
            reply = data.get('structured_output')
            if not isinstance(reply, dict):
                raise ModelAPIError(model, '`claude` returned no structured output.')
            if direct:
                parts = [ToolCallPart(direct, reply)]
            else:
                parts = [ToolCallPart(c['name'], c['arguments']) for c in reply.get('tool_calls', [])]
                parts = parts or [TextPart(reply.get('text', ''))]
        else:
            parts = [TextPart(data.get('result', ''))]

        return ModelResponse(parts=parts, model_name=model, usage=token_usage(data))

    async def request_stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator[str | DeltaToolCalls]:
        system, prompt, schema, direct = prepare(messages, info)
        buffer, sent, started = '', 0, False
        async for kind, value in stream_cli(model, system, prompt, schema, effort):
            if kind == 'text':
                yield value
            elif kind == 'json' and direct:
                yield {0: DeltaToolCall(name=None if started else direct, json_args=value)}
                started = True
            elif kind == 'json':
                # The `{text, tool_calls}` wrapper: stream `text` as it grows.
                buffer += value
                if chunk := partial_text(buffer)[sent:]:
                    sent += len(chunk)
                    yield chunk
            elif kind == 'result':
                claude.reported = token_usage(value)
                if not schema or direct:
                    continue
                reply = value.get('structured_output')
                if not isinstance(reply, dict):
                    raise ModelAPIError(model, '`claude` returned no structured output.')
                if chunk := str(reply.get('text', ''))[sent:]:
                    yield chunk
                for index, call in enumerate(reply.get('tool_calls', [])):
                    yield {index: DeltaToolCall(name=call['name'], json_args=json.dumps(call['arguments']))}

    claude = ClaudeCliModel(request, stream_function=request_stream, model_name=model)
    return claude


def partial_text(buffer: str) -> str:
    """The `text` field of a JSON object that is still being written."""
    try:
        partial = from_json(buffer, allow_partial='trailing-strings')
    except ValueError:
        return ''
    text = partial.get('text') if isinstance(partial, dict) else None
    return text if isinstance(text, str) else ''
