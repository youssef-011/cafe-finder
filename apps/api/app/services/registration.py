import logging
from threading import BoundedSemaphore

from argon2 import PasswordHasher, Type
from argon2.exceptions import HashingError
from psycopg.errors import UniqueViolation
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.db import Database
from app.models.user import EMAIL_UNIQUE_CONSTRAINT
from app.repositories.users import UserRepository
from app.schemas.user import UserRegistration, UserResponse

logger = logging.getLogger("uvicorn.error")


class DuplicateEmail(Exception):
    """The canonical email is already registered."""


class RegistrationUnavailable(Exception):
    """Registration could not be completed safely."""


class RegistrationService:
    def __init__(self, database: Database) -> None:
        self.database = database
        self.hasher = PasswordHasher(
            time_cost=2, memory_cost=19_456, parallelism=1, type=Type.ID
        )
        self.hash_slots = BoundedSemaphore(4)

    def register(self, registration: UserRegistration) -> UserResponse:
        if not self.hash_slots.acquire(blocking=False):
            raise RegistrationUnavailable
        try:
            password_hash = self.hasher.hash(registration.password.get_secret_value())
        except HashingError:
            logger.error('{"event":"registration.hashing_failed"}')
            raise RegistrationUnavailable from None
        finally:
            self.hash_slots.release()

        try:
            with self.database.sessions().begin() as session:
                user = UserRepository(session).add(
                    str(registration.email), password_hash
                )
                return UserResponse(
                    id=user.id, email=user.email, created_at=user.created_at
                )
        except IntegrityError as exc:
            if (
                isinstance(exc.orig, UniqueViolation)
                and exc.orig.diag.constraint_name == EMAIL_UNIQUE_CONSTRAINT
            ):
                raise DuplicateEmail from None
            logger.error('{"event":"registration.integrity_error"}')
            raise RegistrationUnavailable from None
        except (SQLAlchemyError, ValidationError):
            logger.error('{"event":"registration.database_error"}')
            raise RegistrationUnavailable from None
