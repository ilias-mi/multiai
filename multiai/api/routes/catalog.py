"""Agents, skills, tools, MCP servers and settings."""

from typing import Any

from fastapi import APIRouter

from ...application.catalog import mask
from ...domain.models import AppSettings, Kind
from ..deps import Injected

router = APIRouter(prefix='/api')


@router.get('/state')
async def state(services: Injected) -> dict[str, Any]:
    catalog = await services.catalog.snapshot()
    return {
        'backend': services.config.backend,
        'allow_stdio_mcp': services.config.allow_stdio_mcp,
        'debug': services.config.debug.lower() == 'true',
        'default_theme': services.config.theme,
        'settings': await services.settings.get(),
        'catalog': {kind.value: [mask(i) for i in catalog.all(kind)] for kind in Kind},
    }


@router.put('/catalog/{kind}')
async def save(kind: Kind, item: dict[str, Any], services: Injected) -> dict[str, Any]:
    return await services.catalog.save(kind, item)


@router.delete('/catalog/{kind}/{name}', status_code=204)
async def delete(kind: Kind, name: str, services: Injected) -> None:
    await services.catalog.delete(kind, name)


@router.put('/settings')
async def save_settings(settings: AppSettings, services: Injected) -> AppSettings:
    await services.settings.save(settings)
    return settings
