import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from secrets import token_urlsafe

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.clients.google_places import open_google_places
from app.config import JwtSettings, PlacesSettings, Settings
from app.db import Database, DatabaseSettings
from app.routers.auth import (
    invalid_authentication_handler,
    unavailable_authentication_handler,
)
from app.routers.auth import (
    router as auth_router,
)
from app.routers.cafes import router as cafes_router
from app.routers.favorites import (
    favorite_cafe_not_found_handler,
    favorites_unavailable_handler,
)
from app.routers.favorites import (
    router as favorites_router,
)
from app.routers.health import router as health_router
from app.routers.reviews import router as reviews_router
from app.routers.users import router as users_router
from app.services.authentication import AuthenticationService, AuthenticationUnavailable
from app.services.cafes import CafeReadLimiter, CafeService
from app.services.favorites import (
    FavoriteCafeNotFound,
    FavoriteService,
    FavoritesUnavailable,
)
from app.services.passwords import PasswordWork
from app.services.registration import RegistrationService
from app.services.reviews import ReviewService
from app.services.tokens import InvalidAuthentication, JwtTokens

logger = logging.getLogger("uvicorn.error")


def create_app(
    database_settings: DatabaseSettings | None = None,
    jwt_settings: JwtSettings | None = None,
    places_settings: PlacesSettings | None = None,
) -> FastAPI:
    settings = Settings()
    signing = jwt_settings if jwt_settings is not None else JwtSettings()
    places_config = places_settings if places_settings is not None else PlacesSettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(database_settings)
        passwords = PasswordWork()
        app.state.registration = RegistrationService(database, passwords)
        app.state.favorites = FavoriteService(database)
        cafe_read_limiter = CafeReadLimiter()
        app.state.reviews = ReviewService(database, cafe_read_limiter)
        app.state.authentication = None
        if signing.secret is not None:
            tokens = JwtTokens(
                bytes.fromhex(signing.secret.get_secret_value()),
                signing.access_ttl_seconds,
                signing.refresh_ttl_seconds,
            )
            dummy_hash = await run_in_threadpool(passwords.hash, token_urlsafe(32))
            app.state.authentication = AuthenticationService(
                database, passwords, tokens, dummy_hash
            )
        logger.info(
            json.dumps({"event": "api.started", "environment": settings.environment})
        )
        try:
            async with open_google_places(places_config) as places:
                app.state.google_places = places
                app.state.cafes = CafeService(database, places, cafe_read_limiter)
                yield
        finally:
            await run_in_threadpool(database.dispose)

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.include_router(health_router)
    app.include_router(users_router)
    app.include_router(auth_router)
    app.include_router(cafes_router)
    app.include_router(favorites_router)
    app.include_router(reviews_router)
    app.add_exception_handler(FavoriteCafeNotFound, favorite_cafe_not_found_handler)
    app.add_exception_handler(FavoritesUnavailable, favorites_unavailable_handler)
    app.add_exception_handler(InvalidAuthentication, invalid_authentication_handler)
    app.add_exception_handler(
        AuthenticationUnavailable, unavailable_authentication_handler
    )
    return app
