from alembic import context

from app.db import Base, create_db_engine


def include_name(name: str | None, type_: str, _parent_names: object) -> bool:
    """Limit table reflection to application models."""
    return type_ != "table" or (name is not None and name in Base.metadata.tables)


def run_migrations() -> None:
    if context.is_offline_mode():
        context.configure(dialect_name="postgresql", literal_binds=True)
        with context.begin_transaction():
            context.execute("SET LOCAL search_path TO public")
            context.run_migrations()
        return

    engine = create_db_engine()
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                include_name=include_name,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
