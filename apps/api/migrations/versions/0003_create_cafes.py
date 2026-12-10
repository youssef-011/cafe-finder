"""Create the cafes table and its geography index."""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision = "0003_create_cafes"
down_revision = "0002_create_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cafes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("address", sa.String(500), nullable=False),
        sa.Column(
            "location",
            Geography("POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("rating", sa.Float(), nullable=True),
        sa.Column("price_level", sa.SmallInteger(), nullable=True),
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.String(64)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("google_place_id", sa.Text(collation="C"), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_cafes"),
        sa.UniqueConstraint("google_place_id", name="uq_cafes_google_place_id"),
        sa.CheckConstraint(
            "name ~ '[^[:space:]]'", name=op.f("ck_cafes_name_not_blank")
        ),
        sa.CheckConstraint(
            "address ~ '[^[:space:]]'", name=op.f("ck_cafes_address_not_blank")
        ),
        sa.CheckConstraint(
            "NOT ST_IsEmpty(CAST(location AS geometry))",
            name=op.f("ck_cafes_location_not_empty"),
        ),
        sa.CheckConstraint(
            "rating BETWEEN 0 AND 5", name=op.f("ck_cafes_rating_range")
        ),
        sa.CheckConstraint(
            "price_level BETWEEN 0 AND 4", name=op.f("ck_cafes_price_level_range")
        ),
        sa.CheckConstraint(
            "google_place_id <> '' AND google_place_id !~ '[[:space:]]'",
            name=op.f("ck_cafes_google_place_id_nonblank"),
        ),
    )
    op.create_index("ix_cafes_location", "cafes", ["location"], postgresql_using="gist")


def downgrade() -> None:
    op.drop_index("ix_cafes_location", table_name="cafes")
    op.drop_table("cafes")
