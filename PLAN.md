# PLAN.md — Cafe Finder

One task = one prompt = one commit. Do them in order.

## Phase 0 — Foundation
- [x] T0  Git setup by Codex: `git init` (branch `main`), create the public GitHub repo `cafe-finder` with `gh repo create`, add `origin`, commit `AGENTS.md` + `PLAN.md`, push
- [x] T1  Init monorepo (`apps/api`, `apps/web`, `docs`), `.gitignore`, `.editorconfig`, root README skeleton
- [x] T2  API skeleton: FastAPI app, config via env, `/health`, pytest setup, ruff + mypy
- [ ] T3  Docker Compose: Postgres+PostGIS (+ Redis), `.env.example`
- [ ] T4  DB layer: SQLAlchemy 2, Alembic, base model, first migration
- [ ] T5  GitHub Actions CI: lint + tests for api

## Phase 1 — Backend core
- [ ] T6  Users model + register endpoint (argon2) + tests
- [ ] T7  Login + JWT access/refresh + `/me` + tests
- [ ] T8  Cafe model (PostGIS point, name, address, rating, price level, tags, google_place_id)
- [ ] T9  Google Places client (server-side only) + response caching with TTL
- [ ] T10 `GET /cafes/nearby?lat&lng&radius` using PostGIS distance query + pagination
- [ ] T11 `GET /cafes/{id}` + search by name/tag
- [ ] T12 Favorites (add/remove/list) per user
- [ ] T13 Reviews (create/list/aggregate rating) with ownership rules
- [ ] T14 Rate limiting + consistent error format + request logging
- [ ] T15 Seed script with real cafes for one city (Alexandria or Cairo)
- [ ] T16 OpenAPI cleanup + `docs/architecture.md` (diagram + decisions)

## Phase 2 — Design
- [ ] T17 Run `$impeccable teach` → write `PRODUCT.md` and `DESIGN.md`
- [ ] T18 Generate 3 reference directions (Stitch / taste image-to-code), pick one, record why in `docs/design-decisions.md`

## Phase 3 — Frontend
- [ ] T19 Next.js setup, design tokens from `DESIGN.md`, fonts, layout shell
- [ ] T20 Map + nearby list screen (mobile-first, bottom sheet on phones)
- [ ] T21 Cafe detail page + reviews UI
- [ ] T22 Auth screens + favorites
- [ ] T23 Motion pass (page transitions, list stagger, sheet spring), reduced-motion safe
- [ ] T24 `$impeccable audit` + fixes at 360px, 768px, 1280px
- [ ] T25 `$impeccable polish`, Lighthouse pass, SEO + OG image

## Phase 4 — Ship
- [ ] T26 Deploy API (Render/Railway/Fly) + web (Vercel), env wiring
- [ ] T27 Final README: screenshots, architecture diagram, live link, how to run, "what I'd build next"
