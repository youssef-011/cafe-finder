from uuid import UUID, uuid4

from geoalchemy2 import Geography, WKBElement
from sqlalchemy import (
    CheckConstraint,
    Float,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Cafe(Base):
    """An independently sourced catalogue entry with an optional Google place ID."""

    __tablename__ = "cafes"
    __table_args__ = (
        CheckConstraint("name ~ '[^[:space:]]'", name="name_not_blank"),
        CheckConstraint("address ~ '[^[:space:]]'", name="address_not_blank"),
        CheckConstraint(
            "NOT ST_IsEmpty(CAST(location AS geometry))", name="location_not_empty"
        ),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        CheckConstraint("price_level BETWEEN 0 AND 4", name="price_level_range"),
        CheckConstraint(
            "google_place_id <> '' AND google_place_id !~ '[[:space:]]'",
            name="google_place_id_nonblank",
        ),
        UniqueConstraint("google_place_id"),
        Index("ix_cafes_location", "location", postgresql_using="gist"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255))
    address: Mapped[str] = mapped_column(String(500))
    location: Mapped[WKBElement] = mapped_column(
        Geography("POINT", srid=4326, spatial_index=False)
    )
    rating: Mapped[float | None] = mapped_column(Float)
    price_level: Mapped[int | None] = mapped_column(SmallInteger)
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)), server_default=text("'{}'")
    )
    google_place_id: Mapped[str | None] = mapped_column(Text(collation="C"))


Index(
    "ix_cafes_name_prefix",
    func.lower(Cafe.name).label("search_name"),
    postgresql_ops={"search_name": "text_pattern_ops"},
)
Index("ix_cafes_search_tags", func.cafe_search_tags(Cafe.tags), postgresql_using="gin")
