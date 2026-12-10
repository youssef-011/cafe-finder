# Cafe Finder

Cafe Finder is a project for discovering nearby cafés in Egypt using live place data.

## Repository layout

| Directory | Purpose |
| --- | --- |
| [`apps/api`](apps/api) | FastAPI backend with Python 3.12 and PostgreSQL with PostGIS |
| [`apps/web`](apps/web) | Mobile-first web app with Next.js, TypeScript, and Tailwind CSS |
| [`docs`](docs) | Architecture notes and decisions |

## Local services

With Docker running, copy `.env.example` to `.env` in the repository root and set a local `POSTGRES_PASSWORD`. Then run the following commands from the root.

```sh
docker compose up -d --wait
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT PostGIS_Version();"'
docker compose exec redis redis-cli ping
```

The database query prints the PostGIS version and Redis returns `PONG`. PostgreSQL and Redis listen on `127.0.0.1` on ports `5432` and `6379`. Set `POSTGRES_PORT` or `REDIS_PORT` in `.env` if either port is in use. The PostGIS image targets `linux/amd64` and needs x86-64 emulation on ARM hosts.

Run `docker compose down` to stop and remove the containers. The PostgreSQL volume preserves database contents, and Redis cache entries are discarded when its container stops. PostgreSQL applies the initial database name, user, and password when the volume is first created.

## Development status

The API provides a `/health` endpoint and interactive OpenAPI docs. See the [API setup guide](apps/api/README.md) for local run and verification commands, [PLAN.md](PLAN.md) for the implementation order, and [AGENTS.md](AGENTS.md) for project conventions.
