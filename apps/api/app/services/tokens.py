from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

import jwt
from jwt.exceptions import InvalidTokenError

TOKEN_ALGORITHM = "HS256"
TOKEN_ISSUER = "cafe-finder"
type TokenKind = Literal["access", "refresh"]
AUDIENCES: dict[TokenKind, str] = {
    "access": "cafe-finder-api",
    "refresh": "cafe-finder-refresh",
}
TOKEN_TYPES: dict[TokenKind, str] = {"access": "at+jwt", "refresh": "rt+jwt"}


class InvalidAuthentication(Exception):
    """The supplied authentication credentials are invalid."""


class JwtTokens:
    def __init__(self, key: bytes, access_ttl: int, refresh_ttl: int) -> None:
        self._key = key
        self._ttl: dict[TokenKind, int] = {"access": access_ttl, "refresh": refresh_ttl}

    def issue(self, user_id: UUID, kind: TokenKind) -> str:
        now = int(datetime.now(UTC).timestamp())
        return jwt.encode(
            {
                "sub": str(user_id),
                "iss": TOKEN_ISSUER,
                "aud": AUDIENCES[kind],
                "iat": now,
                "exp": now + self._ttl[kind],
                "jti": str(uuid4()),
            },
            self._key,
            algorithm=TOKEN_ALGORITHM,
            headers={"typ": TOKEN_TYPES[kind]},
        )

    def subject(self, token: str, kind: TokenKind) -> UUID:
        if len(token) > 2048:
            raise InvalidAuthentication
        try:
            verified = jwt.decode_complete(
                token,
                self._key,
                algorithms=[TOKEN_ALGORITHM],
                issuer=TOKEN_ISSUER,
                audience=AUDIENCES[kind],
                options={
                    "require": ["sub", "iss", "aud", "iat", "exp", "jti"],
                    "strict_aud": True,
                },
            )
            claims = verified["payload"]
            if (
                verified["header"].get("typ") != TOKEN_TYPES[kind]
                or type(claims["iat"]) is not int
                or type(claims["exp"]) is not int
                or claims["exp"] <= claims["iat"]
            ):
                raise InvalidAuthentication
            subject = UUID(claims["sub"])
            if subject.version != 4 or str(subject) != claims["sub"]:
                raise InvalidAuthentication
            return subject
        except (InvalidTokenError, ValueError, TypeError, OverflowError):
            raise InvalidAuthentication from None
