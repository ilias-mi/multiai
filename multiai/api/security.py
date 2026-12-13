"""The app has no login, so it must only be usable from its own pages."""

from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

CSP = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'"
)


def secure(app: FastAPI, allowed_hosts: list[str]) -> None:
    @app.middleware('http')
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.method not in ('GET', 'HEAD'):
            # Another website cannot send JSON here without a CORS preflight, which is never granted.
            origin = request.headers.get('origin')
            if origin and urlsplit(origin).hostname not in allowed_hosts:
                return JSONResponse({'detail': 'Cross-origin request refused'}, 403)
            if request.method != 'DELETE' and not request.headers.get('content-type', '').startswith(
                'application/json'
            ):
                return JSONResponse({'detail': 'Send application/json'}, 415)
        response = await call_next(request)
        # Nothing may leave the browser for another server, e.g. images in replies.
        response.headers['Content-Security-Policy'] = CSP
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    # Accepting only local Host headers blocks DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
