from typing import Annotated, cast

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status

from app.openapi import (
    CREDENTIALS_EXAMPLE,
    RATE_LIMITED,
    USER_EXAMPLE,
    error_doc,
    json_example,
    unavailable,
)
from app.routers.protection import limit_client
from app.routers.validation import RedactedValidationRoute
from app.schemas.user import UserRegistration, UserResponse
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
    summary="Register a new account",
    description=(
        "Register with an email and a 15–128 character password. "
        "The email is normalized for case-insensitive uniqueness. Sign in to obtain tokens."
    ),
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_client("registration"))],
    responses={
        201: json_example("The new account profile.", USER_EXAMPLE),
        409: error_doc(
            "The normalized email is already in use.", "Email is already registered."
        ),
        422: error_doc(
            "Invalid registration fields.", RegistrationRoute.validation_message
        ),
        429: RATE_LIMITED,
        503: unavailable("Registration is unavailable."),
    },
)
def register_user(
    registration: Annotated[
        UserRegistration, Body(openapi_examples=CREDENTIALS_EXAMPLE)
    ],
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
