import logging

from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.db import Database
from app.repositories.users import UserRepository
from app.schemas.auth import AccessTokenResponse, TokenPairResponse
from app.schemas.user import UserCredentials, UserResponse
from app.services.passwords import PasswordWork, PasswordWorkBusy
from app.services.tokens import InvalidAuthentication, JwtTokens, TokenKind

logger = logging.getLogger("uvicorn.error")


class AuthenticationUnavailable(Exception):
    """Authentication cannot be completed right now."""


class AuthenticationService:
    def __init__(
        self,
        database: Database,
        passwords: PasswordWork,
        tokens: JwtTokens,
        dummy_hash: str,
    ) -> None:
        self._database = database
        self._passwords = passwords
        self._tokens = tokens
        self._dummy_hash = dummy_hash

    def login(self, credentials: UserCredentials) -> TokenPairResponse:
        try:
            with self._database.sessions()() as session:
                user = UserRepository(session).find_by_email(str(credentials.email))
                subject = user.id if user is not None else None
                encoded_hash = (
                    user.password_hash if user is not None else self._dummy_hash
                )
        except (SQLAlchemyError, ValidationError):
            logger.error('{"event":"authentication.database_error"}')
            raise AuthenticationUnavailable from None

        try:
            verified = self._passwords.verify(
                encoded_hash, credentials.password.get_secret_value()
            )
        except PasswordWorkBusy:
            raise AuthenticationUnavailable from None
        except (InvalidHashError, VerificationError):
            logger.error('{"event":"authentication.verification_error"}')
            raise AuthenticationUnavailable from None
        if subject is None or not verified:
            raise InvalidAuthentication

        return TokenPairResponse(
            access_token=self._tokens.issue(subject, "access"),
            refresh_token=self._tokens.issue(subject, "refresh"),
        )

    def refresh(self, token: str) -> AccessTokenResponse:
        user = self._user_for_token(token, "refresh")
        return AccessTokenResponse(access_token=self._tokens.issue(user.id, "access"))

    def current_user(self, token: str) -> UserResponse:
        return self._user_for_token(token, "access")

    def _user_for_token(self, token: str, kind: TokenKind) -> UserResponse:
        subject = self._tokens.subject(token, kind)
        try:
            with self._database.sessions()() as session:
                user = UserRepository(session).get(subject)
                if user is None:
                    raise InvalidAuthentication
                return UserResponse(
                    id=user.id, email=user.email, created_at=user.created_at
                )
        except (SQLAlchemyError, ValidationError):
            logger.error('{"event":"authentication.database_error"}')
            raise AuthenticationUnavailable from None
