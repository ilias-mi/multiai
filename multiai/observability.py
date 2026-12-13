"""Logs and traces through Logfire (OpenTelemetry). Nothing leaves the machine without LOGFIRE_TOKEN."""

import logging

import logfire
from fastapi import FastAPI
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

from .settings import Settings


def configure(settings: Settings) -> None:
    logfire.configure(
        service_name='multiai',
        send_to_logfire='if-token-present',
        console=logfire.ConsoleOptions(min_log_level=settings.log_level, span_style='indented'),
        inspect_arguments=False,
    )
    logfire.instrument_pydantic_ai(include_content=settings.log_content, include_binary_content=False)
    # Standard `logging` calls join the same stream, inside the span they happen in.
    logging.basicConfig(level=settings.log_level.upper(), handlers=[logfire.LogfireLoggingHandler()], force=True)
    for noisy in ('httpx', 'httpx2', 'mcp', 'aiosqlite', 'alembic', 'uvicorn.access'):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def instrument(app: FastAPI) -> None:
    """A span per request. (`logfire.instrument_fastapi` breaks app startup on FastAPI 0.168.)"""
    FastAPIInstrumentor.instrument_app(app, exclude_spans=['receive', 'send'])
