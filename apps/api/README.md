# API

The FastAPI backend runs on Python 3.12. Use [uv](https://docs.astral.sh/uv/) to install the locked dependencies and run the server from `apps/api`.

```sh
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --reload
```

Open <http://127.0.0.1:8000/docs> for the interactive API reference. `GET /health` returns HTTP 200 and `{"status":"ok"}` when the API can serve requests. This is a liveness endpoint and requires no external services.

## Environment settings

Set these in the process environment or in an optional `apps/api/.env` file. Process environment variables take precedence.

| Variable | Default | Effect |
| --- | --- | --- |
| `CAFE_FINDER_APP_NAME` | `Cafe Finder API` | Title in the OpenAPI docs |
| `CAFE_FINDER_ENVIRONMENT` | `development` | Startup log environment label. Accepts `development`, `test`, or `production`. |

## Database migrations

Start the database using the [local services instructions](../../README.md#local-services). Alembic and SQLAlchemy use the same `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_PORT` settings from the repository root `.env`. The database host defaults to `127.0.0.1`. Set `POSTGRES_HOST` to use another host. Process environment variables take precedence for all database settings.

Run these commands from `apps/api` after `uv sync --locked`.

```sh
uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked alembic check
```

The API and migrations use the `public` schema. The initial revision, `0001_enable_postgis`, enables PostGIS if needed. On a fresh database, the PostgreSQL server needs the PostGIS extension files and the migration role needs permission to enable it. A downgrade to `base` removes the Alembic revision marker and preserves the shared extension.

Repository code can create an engine with `create_db_engine()` and use `create_session_factory(engine)` to open a session for each unit of work. Use `Base` for new ORM models and import their modules in the Alembic environment so autogeneration sees their tables. Autogeneration reflects only modeled tables, keeping PostGIS objects outside its scope. Write table-drop migrations explicitly. The API liveness endpoint can still run without database settings or a database connection.

## Verification

GitHub Actions runs these commands on Python 3.12 for pushes to `main` and pull requests targeting `main`. The current tests run without starting PostgreSQL or Redis.

```sh
uv sync --locked --dev
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
```
