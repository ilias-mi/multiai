"""The HTTP application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .. import bootstrap
from ..domain.errors import DomainError, NotFound
from ..domain.ports import ModelProvider
from ..settings import ROOT, Settings
from .routes import catalog, chat, requests, studio
from .security import secure

DIST = ROOT / 'frontend' / 'dist'


def create_app(config: Settings | None = None, provider: ModelProvider | None = None) -> FastAPI:
    config = config or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with bootstrap.services(config, provider) as services:
            app.state.services = services
            yield

    app = FastAPI(title='multiai', lifespan=lifespan)
    secure(app, [h.strip() for h in config.allowed_hosts.split(',')])

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, error: DomainError) -> JSONResponse:
        return JSONResponse({'detail': str(error)}, 404 if isinstance(error, NotFound) else 422)

    for module in (catalog, chat, requests, studio):
        app.include_router(module.router)

    if DIST.is_dir():
        app.mount('/', StaticFiles(directory=DIST, html=True), name='web')
    else:

        @app.get('/')
        def not_built() -> PlainTextResponse:
            return PlainTextResponse('Web UI not built. Run: cd frontend && npm install && npm run build', 503)

    return app
