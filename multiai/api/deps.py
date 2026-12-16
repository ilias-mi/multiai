from typing import Annotated

from fastapi import Depends, HTTPException, Request

from ..bootstrap import Services

LOCAL_USER = 'local'


def get_services(request: Request) -> Services:
    return request.app.state.services


def get_user(request: Request) -> str:
    """Who sends the request, as the authenticating proxy in front of the app says (see `Settings.user_header`)."""
    header = get_services(request).config.user_header
    if not header:
        return LOCAL_USER
    user = request.headers.get(header, '').strip()
    if not 0 < len(user) <= 200:
        raise HTTPException(401, 'Not signed in')
    return user


Injected = Annotated[Services, Depends(get_services)]
User = Annotated[str, Depends(get_user)]
