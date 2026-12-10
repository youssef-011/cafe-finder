from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.routers.protection import RATE_LIMIT_RESPONSE, limit_client
from app.routers.validation import RedactedValidationRoute
from app.schemas.user import ErrorResponse, UserRegistration, UserResponse
from app.services.registration import (
    DuplicateEmail,
    RegistrationService,
    RegistrationUnavailable,
)


class RegistrationRoute(RedactedValidationRoute):
    validation_message = "Enter a valid email and a 15–128 character password."


router = APIRouter(prefix="/users", tags=["users"], route_class=RegistrationRoute)


def get_registration_service(request: Request) -> RegistrationService:
    return cast(RegistrationService, request.app.state.registration)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_client("registration"))],
    responses={
        **RATE_LIMIT_RESPONSE,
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
