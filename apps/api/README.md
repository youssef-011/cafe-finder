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

## Verification

```sh
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
```
