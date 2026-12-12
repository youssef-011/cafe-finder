from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy.engine import Connection

from app.db import Base, create_db_engine
from app.models import cafe as cafe
from app.models import favorite as favorite
from app.models import refresh_session as refresh_session
from app.models import review as review
from app.models import user as user

target_metadata = Base.metadata


def include_name(name: str | None, type_: str, _parent_names: object) -> bool:
    """Limit table reflection to application models."""
    return type_ != "table" or (name is not None and name in target_metadata.tables)


def run_online(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_name=include_name,
        render_item=alembic_helpers.render_item,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(dialect_name="postgresql", literal_binds=True)
        with context.begin_transaction():
            context.execute("SET LOCAL search_path TO public")
            context.run_migrations()
        return

    supplied_connection = context.config.attributes.get("connection")
    if isinstance(supplied_connection, Connection):
        run_online(supplied_connection)
        return

    engine = create_db_engine()
    try:
        with engine.connect() as connection:
            run_online(connection)
    finally:
        engine.dispose()


run_migrations()
