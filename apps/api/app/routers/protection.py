import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from ipaddress import IPv6Address, IPv6Network, ip_address
from time import perf_counter
from typing import cast

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.schemas.user import ErrorResponse
from app.services.rate_limit import Policy, RateLimiter, RateLimitExceeded

logger = logging.getLogger("uvicorn.error")
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
RATE_LIMIT_RESPONSE: dict[int | str, dict[str, object]] = {
    429: {"model": ErrorResponse}
}


def get_rate_limiter(request: Request) -> RateLimiter:
    return cast(RateLimiter, request.app.state.rate_limiter)


def client_identity(request: Request) -> str:
    # Only the ASGI server may apply a trusted proxy's forwarding information.
    if request.client is None:
        return "unknown"
    try:
        address = ip_address(request.client.host)
    except ValueError:
        return "unknown"
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(IPv6Network((int(address), 64), strict=False))
    return str(address)


def limit_client(policy: Policy) -> Callable[[Request], Awaitable[None]]:
    async def admit(request: Request) -> None:
        await get_rate_limiter(request).check(policy, client_identity(request))

    return admit


def error_response(
    status: int, detail: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(detail=detail).model_dump(),
        headers=headers,
    )


async def http_error_handler(_: Request, exc: Exception) -> JSONResponse:
    error = cast(HTTPException, exc)
    detail = error.detail if isinstance(error.detail, str) else "Request failed."
    return error_response(error.status_code, detail, error.headers)


async def validation_error_handler(_: Request, _exc: Exception) -> JSONResponse:
    return error_response(422, "Invalid request.")


async def unexpected_error_handler(_: Request, _exc: Exception) -> JSONResponse:
    return error_response(500, "Internal server error.")


async def rate_limit_handler(_: Request, exc: Exception) -> JSONResponse:
    error = cast(RateLimitExceeded, exc)
    return error_response(
        429,
        "Rate limit exceeded.",
        {"Retry-After": str(error.retry_after), "Cache-Control": "no-store"},
    )


async def unavailable_rate_limit_handler(_: Request, _exc: Exception) -> JSONResponse:
    return error_response(
        503, "Request protection is unavailable.", {"Cache-Control": "no-store"}
    )


class RequestLogMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = perf_counter()
        status = 500

        async def record_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self._app(scope, receive, record_status)
        finally:
            route = scope.get("route")
            method = scope["method"]
            logger.info(
                json.dumps(
                    {
                        "event": "api.request",
                        "method": method if method in METHODS else "OTHER",
                        "route": route.path_format
                        if isinstance(route, APIRoute)
                        else None,
                        "status": status,
                        "duration_ms": round((perf_counter() - started) * 1000, 2),
                    }
                )
            )
