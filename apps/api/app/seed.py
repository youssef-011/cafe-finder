import argparse
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from argon2.exceptions import HashingError
from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import DatabaseSettings, create_db_engine, create_session_factory
from app.models.cafe import Cafe
from app.models.favorite import Favorite
from app.models.review import Review
from app.models.user import User
from app.repositories.cafes import CafeRepository
from app.schemas.review import ReviewWrite
from app.schemas.user import UserRegistration
from app.seed_data import load_catalogue
from app.services.passwords import PasswordWork

DEMO_TARGET = "cafe_finder_demo"
DOTENV = Path(__file__).resolve().parents[3] / ".env"
SEEDED_AT = datetime(2026, 12, 1, 12, tzinfo=UTC)
DEMO_USERS = {
    "nour.demo@example.com": UUID("75ae9a87-38bf-4e5b-8026-2d491e003ffa"),
    "sami.demo@example.com": UUID("6eb4ed0a-09ee-4e42-8da7-cfd34cc13de7"),
}
FAVORITES = (
    ("nour.demo@example.com", "osm-12301787202"),
    ("nour.demo@example.com", "demo-lantern-reading"),
    ("nour.demo@example.com", "demo-indigo-roastery"),
    ("nour.demo@example.com", "demo-citrus-cafe"),
    ("sami.demo@example.com", "osm-1262216203"),
    ("sami.demo@example.com", "demo-copper-cup"),
)
REVIEWS = (
    ("nour.demo@example.com", "demo-lantern-reading", 5, "A quiet table for reading."),
    (
        "sami.demo@example.com",
        "demo-lantern-reading",
        4,
        "Good light and a small menu.",
    ),
    (
        "nour.demo@example.com",
        "demo-indigo-roastery",
        5,
        "Quick service and bright filter coffee.",
    ),
    (
        "sami.demo@example.com",
        "demo-copper-cup",
        3,
        "Busy at brunch, with plenty of seating.",
    ),
    (
        "nour.demo@example.com",
        "demo-citrus-cafe",
        4,
        "The shaded patio worked for a group.",
    ),
    (
        "sami.demo@example.com",
        "demo-mint-tea-house",
        2,
        "A quiet room, though the tea arrived cold.",
    ),
)


class DemoSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAFE_FINDER_DEMO_",
        env_file=DOTENV,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )
    password: SecretStr | None = None


class SeedRefused(Exception):
    """The demonstration seed cannot be safely applied."""


@dataclass(frozen=True)
class SeedResult:
    cafes: int
    users: int
    favorites: int
    reviews: int


def _record_id(key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"https://cafe-finder.invalid/seed/cairo/{key}")


def _require_demo_target(database: DatabaseSettings, environment: str) -> None:
    if environment not in {"development", "test"}:
        raise SeedRefused("Seeding is permitted only in development or test.")
    if database.host not in {"127.0.0.1", "::1"}:
        raise SeedRefused(
            "Use a literal loopback address for the demo PostgreSQL server."
        )
    if (database.db, database.user) != (DEMO_TARGET, DEMO_TARGET):
        raise SeedRefused(f"The database and database role must both be {DEMO_TARGET}.")


def _add_users(session: Session, password: SecretStr | None) -> int:
    matches = session.scalars(
        select(User).where(
            User.id.in_(DEMO_USERS.values()) | User.email.in_(DEMO_USERS.keys())
        )
    )
    existing = set()
    for user in matches:
        if DEMO_USERS.get(user.email) != user.id:
            raise SeedRefused("A demo account conflicts with an existing account.")
        existing.add(user.email)

    missing = DEMO_USERS.keys() - existing
    if missing and password is None:
        raise SeedRefused(
            "Set CAFE_FINDER_DEMO_PASSWORD before creating demo accounts."
        )
    passwords = PasswordWork()
    for email in sorted(missing):
        credentials = UserRegistration.model_validate(
            {"email": email, "password": password}
        )
        session.add(
            User(
                id=DEMO_USERS[email],
                email=str(credentials.email),
                password_hash=passwords.hash(credentials.password.get_secret_value()),
                created_at=SEEDED_AT,
            )
        )
    session.flush()
    return len(missing)


def seed_demo(
    database: DatabaseSettings, environment: str, password: SecretStr | None
) -> SeedResult:
    _require_demo_target(database, environment)
    catalogue = load_catalogue()
    cafe_ids = {key: _record_id(key) for key in catalogue}
    # Pin the actual TCP destination independently of libpq environment defaults.
    engine = create_db_engine(database, hostaddr=database.host)
    try:
        with create_session_factory(engine).begin() as session:
            name, role = session.execute(
                text("SELECT current_database(), session_user")
            ).one()
            if (name, role) != (DEMO_TARGET, DEMO_TARGET):
                raise SeedRefused(
                    "Connected database or login role does not match the demo target."
                )
            # Serialize seeds against the same database for stable insert-only reruns.
            session.execute(text("SELECT pg_advisory_xact_lock(1761656451)"))
            user_count = _add_users(session, password)
            existing_cafes = set(
                session.scalars(select(Cafe.id).where(Cafe.id.in_(cafe_ids.values())))
            )
            repository = CafeRepository(session)
            for key, cafe in catalogue.items():
                if cafe_ids[key] not in existing_cafes:
                    repository.add(cafe, cafe_id=cafe_ids[key])

            favorites = session.scalars(
                insert(Favorite)
                .values(
                    [
                        {
                            "user_id": DEMO_USERS[email],
                            "cafe_id": cafe_ids[key],
                            "created_at": SEEDED_AT + timedelta(minutes=index),
                        }
                        for index, (email, key) in enumerate(FAVORITES)
                    ]
                )
                .on_conflict_do_nothing(
                    index_elements=[Favorite.user_id, Favorite.cafe_id]
                )
                .returning(Favorite.cafe_id)
            ).all()

            review_rows = []
            for index, (email, key, rating, comment) in enumerate(REVIEWS):
                review = ReviewWrite(
                    rating=rating, comment=f"Fictional demo review · {comment}"
                )
                timestamp = SEEDED_AT + timedelta(minutes=index)
                review_rows.append(
                    {
                        "id": _record_id(f"review/{email}/{key}"),
                        "user_id": DEMO_USERS[email],
                        "cafe_id": cafe_ids[key],
                        "rating": review.rating,
                        "comment": review.comment,
                        "created_at": timestamp,
                        "updated_at": timestamp,
                    }
                )
            reviews = session.scalars(
                insert(Review)
                .values(review_rows)
                .on_conflict_do_nothing(index_elements=[Review.user_id, Review.cafe_id])
                .returning(Review.id)
            ).all()
            return SeedResult(
                len(cafe_ids) - len(existing_cafes),
                user_count,
                len(favorites),
                len(reviews),
            )
    finally:
        engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Seed a dedicated local Cafe Finder demo database."
    )
    parser.add_argument(
        "--confirm",
        required=True,
        choices=[DEMO_TARGET],
        help="Confirm the demo database target.",
    )
    parser.parse_args(argv)
    try:
        api_dotenv = Path(__file__).resolve().parents[1] / ".env"
        environment = Settings(_env_file=(DOTENV, api_dotenv)).environment
        result = seed_demo(DatabaseSettings(), environment, DemoSettings().password)
    except SeedRefused as exc:
        print(f"Seed refused. {exc}", file=sys.stderr)
        return 1
    except (SQLAlchemyError, ValidationError, OSError, ValueError, HashingError):
        print(
            "Seed failed. Check the demo database, migrations, dataset, and password settings.",
            file=sys.stderr,
        )
        return 1
    print(
        f"Inserted {result.cafes} cafes, {result.users} demo users, "
        f"{result.favorites} favorites, and {result.reviews} fictional reviews."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
