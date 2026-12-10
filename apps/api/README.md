# API

The FastAPI backend runs on Python 3.12. Use [uv](https://docs.astral.sh/uv/) to install the locked dependencies and run the server from `apps/api`.

```sh
uv sync --locked
uv run --locked uvicorn app.main:create_app --factory --reload
```

Open <http://127.0.0.1:8000/docs> for the interactive API reference. `GET /health` returns HTTP 200 and `{"status":"ok"}` when the API can serve requests. This is a liveness endpoint and requires no external services.

## User registration

Run the database migrations before calling `POST /users/register`. The endpoint accepts an email and a 15–128 character password. Emails are normalized and compared case-insensitively. A successful request returns HTTP 201 with the user ID, email, and creation time. Invalid input returns 422, an already registered email returns 409, and an unavailable registration service returns 503.

```json
{"email":"visitor@example.com","password":"example-passphrase-only"}
```

```json
{"id":"d82d684e-4761-4edc-a9da-2f7b6dd82b34","email":"visitor@example.com","created_at":"2026-12-10T10:00:00Z"}
```

Each worker owns a lazily initialized SQLAlchemy engine and a shared session factory. The registration service owns the transaction and commits before a 201 is returned. Password hashing happens before a session is opened. The worker permits four concurrent Argon2id hashes and returns 503 if all slots are occupied.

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

Revision `0002_create_users` adds the users table. Downgrading that revision drops the users table and its data. Use `Base` for new ORM models and import their modules in the Alembic environment so autogeneration sees their tables. Autogeneration reflects only modeled tables, keeping PostGIS objects outside its scope. Write table-drop migrations explicitly. The API liveness endpoint can still run without database settings or a database connection.

## Verification

GitHub Actions runs these commands on Python 3.12 for pushes to `main` and pull requests targeting `main`. CI provides an isolated PostGIS service. Each integration test creates a uniquely named database from `template0` and deletes only that database when it finishes. Redis is independent of registration.

```sh
uv sync --locked --dev
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
```

For local integration tests, use a separate disposable PostGIS container with `POSTGRES_USER` and `POSTGRES_DB` set to `cafe_finder_test`. Publish container port 5432 to a free loopback port other than 5432, and set `CAFE_FINDER_TEST_POSTGRES_PORT` to that port and `CAFE_FINDER_TEST_POSTGRES_PASSWORD` to that container's password before running pytest. Without these opt-in variables the integration tests are skipped. The tests do not use the development `.env` or its database.
