import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID, uuid4

from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.db import Database
from app.models.refresh_session import RefreshSession
from app.repositories.refresh_sessions import RefreshSessionRepository
from app.repositories.users import UserRepository
from app.schemas.auth import TokenPairResponse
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

        family = uuid4()
        expires = self._tokens.refresh_deadline()
        pair = self._pair(subject, family, expires)
        with self._transaction() as families:
            families.add(
                RefreshSession(
                    id=family,
                    user_id=subject,
                    expires_at=expires,
                    digest=sha256(pair.refresh_token.encode()).hexdigest(),
                )
            )
        return pair

    @contextmanager
    def _transaction(self) -> Iterator[RefreshSessionRepository]:
        try:
            with self._database.sessions().begin() as session:
                yield RefreshSessionRepository(session)
        except (SQLAlchemyError, ValidationError):
            logger.error('{"event":"authentication.database_error"}')
            raise AuthenticationUnavailable from None

    def _pair(
        self, subject: UUID, family: UUID, expires: datetime
    ) -> TokenPairResponse:
        return TokenPairResponse(
            access_token=self._tokens.issue(subject, "access"),
            refresh_token=self._tokens.issue(
                subject, "refresh", family=family, expires_at=expires
            ),
        )

    def refresh(self, token: str) -> TokenPairResponse:
        subject, family = self._tokens.identity(token, "refresh")
        if family is None:
            raise InvalidAuthentication
        with self._transaction() as families:
            row = families.lock(family)
            if (
                row is None
                or row.user_id != subject
                or row.expires_at <= datetime.now(UTC)
            ):
                raise InvalidAuthentication
            if row.digest == sha256(token.encode()).hexdigest():
                pair = self._pair(subject, family, row.expires_at)
                row.digest = sha256(pair.refresh_token.encode()).hexdigest()
                return pair
            families.revoke(row)
        # Commit replay revocation before reporting failure.
        raise InvalidAuthentication

    def logout(self, token: str) -> None:
        subject, family = self._tokens.identity(token, "refresh")
        if family is None:
            raise InvalidAuthentication
        with self._transaction() as families:
            row = families.lock(family)
            if row is not None and row.user_id == subject:
                families.revoke(row)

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
