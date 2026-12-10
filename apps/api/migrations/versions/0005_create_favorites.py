"""Add per-user cafe favorites."""

import sqlalchemy as sa
from alembic import op

revision = "0005_create_favorites"
down_revision = "0004_index_cafe_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "favorites",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cafe_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id", "cafe_id", name="pk_favorites"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_favorites_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["cafe_id"],
            ["cafes.id"],
            name="fk_favorites_cafe_id_cafes",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_favorites_user_feed", "favorites", ["user_id", "created_at", "cafe_id"]
    )
    op.create_index("ix_favorites_cafe_id", "favorites", ["cafe_id"])


def downgrade() -> None:
    op.drop_table("favorites")
