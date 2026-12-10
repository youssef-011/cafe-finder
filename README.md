# Cafe Finder

Cafe Finder is a project for discovering nearby cafés in Egypt using live place data.

## Repository layout

| Directory | Purpose |
| --- | --- |
| [`apps/api`](apps/api) | FastAPI backend with Python 3.12 and PostgreSQL with PostGIS |
| [`apps/web`](apps/web) | Mobile-first web app with Next.js, TypeScript, and Tailwind CSS |
| [`docs`](docs) | Architecture notes and decisions |

## Development status

The API provides a `/health` endpoint and interactive OpenAPI docs. See the [API setup guide](apps/api/README.md) for local run and verification commands, [PLAN.md](PLAN.md) for the implementation order, and [AGENTS.md](AGENTS.md) for project conventions.
