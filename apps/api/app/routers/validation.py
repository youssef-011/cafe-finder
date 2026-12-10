from collections.abc import Callable, Coroutine

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.schemas.user import ErrorResponse


class RedactedValidationRoute(APIRoute):
    validation_message = "Invalid authentication request."

    def get_route_handler(
        self,
    ) -> Callable[[Request], Coroutine[object, object, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                error = ErrorResponse(detail=self.validation_message)
                return JSONResponse(status_code=422, content=error.model_dump())

        return handle
