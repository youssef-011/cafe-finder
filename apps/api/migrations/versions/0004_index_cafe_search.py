"""Index case-insensitive cafe name prefixes and exact tags."""

import sqlalchemy as sa
from alembic import op

revision = "0004_index_cafe_search"
down_revision = "0003_create_cafes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION cafe_search_tags(character varying[]) RETURNS text[]
        LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
        AS $$ SELECT ARRAY(SELECT lower(tag) FROM unnest($1) AS entry(tag)) $$
    """)
    op.create_index(
        "ix_cafes_name_prefix", "cafes", [sa.text("lower(name) text_pattern_ops")]
    )
    op.create_index(
        "ix_cafes_search_tags",
        "cafes",
        [sa.text("cafe_search_tags(tags)")],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_cafes_search_tags", table_name="cafes")
    op.drop_index("ix_cafes_name_prefix", table_name="cafes")
    op.execute("DROP FUNCTION cafe_search_tags(character varying[])")
