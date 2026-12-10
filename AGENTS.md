# AGENTS.md — Cafe Finder

## Project
Cafe Finder: find cafes near you (focus: Egypt) with live place data.
Monorepo:
- `apps/api`  → FastAPI (Python 3.12), PostgreSQL + PostGIS, SQLAlchemy 2 + Alembic
- `apps/web`  → Next.js (App Router, TypeScript), Tailwind, mobile-first
- `docs/`     → architecture notes, ADRs

## Working rules (follow strictly)
1. Work on ONE task from `PLAN.md` per prompt. Do not start the next task.
2. After the task: run tests + linters. If anything fails, fix it before committing.
3. Make exactly ONE commit per task, using Conventional Commits:
   `feat(api): add user registration endpoint`
   Allowed types: feat, fix, refactor, test, docs, chore, style, perf.
4. Tick the task in `PLAN.md` (`- [x]`) inside the same commit.
4b. You own all git work: repo creation (`gh repo create`), branch, commits, and `git push origin main` after every commit. I never run git commands myself. If `gh` is not authenticated, stop and tell me the exact command to run.
4c. Commit only files related to the task. Check `git status` before committing. Never use `git add .` blindly, never force-push, never rewrite history.
5. Stop and print: what changed, files touched, how to run/verify, and any decision I should review.
6. Never leave `TODO`, placeholders, or half-finished code.
7. Never commit secrets. Use `.env` (git-ignored) and keep `.env.example` updated.

## Backend standards
- Layers: router → service → repository. No DB calls inside routers.
- Pydantic v2 schemas for all input/output. No raw dicts in responses.
- Auth: JWT access + refresh tokens, password hashing with argon2.
- Third-party API keys (Google Places) live ONLY on the server. The web app calls our API.
- Cache external API results (Redis or DB table with TTL) to control cost.
- Rate limit public endpoints. Validate everything. Consistent error format.
- Every endpoint has at least one test (pytest + httpx). Target: tests for happy path + one failure path.
- Structured logging and a `/health` endpoint.

## Frontend standards
- Mobile-first: design for 360px width first, then scale up.
- Respect `prefers-reduced-motion`. Animations are subtle (opacity/translate, 150–400ms).
- Accessible: semantic HTML, focus states, contrast, labels.
- No default template look: custom type pairing, intentional palette from `DESIGN.md`.
- Before any UI work, read `DESIGN.md` and use the `$impeccable` and taste skills if installed.

## Definition of done (per task)
- Code + tests pass locally
- Lint/format clean
- README/docs updated if behavior changed
- One clean commit
