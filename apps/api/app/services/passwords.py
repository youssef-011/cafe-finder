from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError


class PasswordWorkBusy(Exception):
    """The worker has no available password hashing slots."""


class PasswordWork:
    def __init__(self) -> None:
        self._hasher = PasswordHasher(
            time_cost=2, memory_cost=19_456, parallelism=1, type=Type.ID
        )
        self._slots = BoundedSemaphore(4)

    @contextmanager
    def _slot(self) -> Iterator[None]:
        if not self._slots.acquire(blocking=False):
            raise PasswordWorkBusy
        try:
            yield
        finally:
            self._slots.release()

    def hash(self, password: str) -> str:
        with self._slot():
            return self._hasher.hash(password)

    def verify(self, encoded_hash: str, password: str) -> bool:
        with self._slot():
            try:
                return self._hasher.verify(encoded_hash, password)
            except VerifyMismatchError:
                return False
