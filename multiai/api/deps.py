from typing import Annotated

from fastapi import Depends, Request

from ..bootstrap import Services


def get_services(request: Request) -> Services:
    return request.app.state.services


Injected = Annotated[Services, Depends(get_services)]
