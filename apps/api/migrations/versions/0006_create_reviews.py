"""Store user reviews and support cafe-scoped reads."""

import sqlalchemy as sa
from alembic import op

revision = "0006_create_reviews"
down_revision = "0005_create_favorites"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cafe_id", sa.Uuid(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reviews"),
        sa.UniqueConstraint("user_id", "cafe_id", name="uq_reviews_user_id_cafe_id"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_reviews_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["cafe_id"],
            ["cafes.id"],
            name="fk_reviews_cafe_id_cafes",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "rating BETWEEN 1 AND 5", name=op.f("ck_reviews_rating_range")
        ),
        sa.CheckConstraint(
            "char_length(comment) BETWEEN 1 AND 2000 AND comment ~ '[^[:space:]]'",
            name=op.f("ck_reviews_comment_valid"),
        ),
    )
    op.create_index("ix_reviews_cafe_feed", "reviews", ["cafe_id", "created_at", "id"])


def downgrade() -> None:
    op.drop_table("reviews")
