from collections.abc import Callable, Coroutine
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.schemas.user import ErrorResponse, UserRegistration, UserResponse
from app.services.registration import (
    DuplicateEmail,
    RegistrationService,
    RegistrationUnavailable,
)


class RegistrationRoute(APIRoute):
    def get_route_handler(
        self,
    ) -> Callable[[Request], Coroutine[object, object, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                error = ErrorResponse(
                    detail="Enter a valid email and a 15–128 character password."
                )
                return JSONResponse(status_code=422, content=error.model_dump())

        return handle


router = APIRouter(prefix="/users", tags=["users"], route_class=RegistrationRoute)


def get_registration_service(request: Request) -> RegistrationService:
    return cast(RegistrationService, request.app.state.registration)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def register_user(
    registration: UserRegistration,
    service: Annotated[RegistrationService, Depends(get_registration_service)],
) -> UserResponse:
    try:
        return service.register(registration)
    except DuplicateEmail:
        raise HTTPException(
            status_code=409, detail="Email is already registered."
        ) from None
    except RegistrationUnavailable:
        raise HTTPException(
            status_code=503, detail="Registration is unavailable."
        ) from None
