![Cafe Finder. Find your kind of café. Neighbourhood discovery in Cairo.](docs/portfolio/cover.webp)

# Cafe Finder

**Find your kind of café.** Cafe Finder is a full-stack café discovery application for Cairo. A Next.js map and catalogue share a FastAPI backend for geospatial search, favorites and community reviews.

[![API CI](https://github.com/youssef-011/cafe-finder/actions/workflows/api-ci.yml/badge.svg?branch=main)](https://github.com/youssef-011/cafe-finder/actions/workflows/api-ci.yml) [![Web CI](https://github.com/youssef-011/cafe-finder/actions/workflows/web-ci.yml/badge.svg?branch=main)](https://github.com/youssef-011/cafe-finder/actions/workflows/web-ci.yml)

**Demo availability:** recorded walkthrough and reproducible loopback-only setup. Public hosting is deferred under a $0 budget.

[Showcase](#application-showcase) · [Stack](#technology-stack) · [Architecture](#system-architecture) · [API](#api-reference) · [Run locally](#getting-started) · [Test results](#testing-and-quality-assurance)

## Project Overview

A student looking for a quiet table and a group meeting after work may start in the same neighbourhood and choose different cafés. Nearby discovery ranks places by distance from a selected district or shared location. Catalogue search lets readers start with a name or amenity and refine by price and available ratings.

Both views read the same 34-place Cairo catalogue. PostGIS handles distances in metres, while PostgreSQL keeps personal favorites, review ownership and community ratings consistent across sessions.

## Key Features

| Area | Implemented capabilities |
| --- | --- |
| Nearby discovery | Choose a district or share a location, adjust the radius, select a map marker or its matching list row, and page through results ordered by distance. |
| Catalogue search | Combine a case-insensitive name prefix or exact amenity tag with a minimum catalogue rating and price level. Sort by name or rating. Filters and pagination are preserved in the URL. |
| Accounts and favorites | Register, sign in, refresh a session, sign out, and save or remove cafés from a personal list. |
| Community reviews | Publish one review per café, find it again on another device, edit it or confirm deletion. The community average and count reflect those changes. Catalogue ratings remain separate, and unavailable values stay unlisted. |
| Responsive interaction | Keyboard-operable markers, visible focus, reduced-motion support, a mobile map sheet and a full-list view. The list remains usable when street tiles fail. Fictional venues and seeded reviews carry visible labels. |

## Application Showcase

![Recorded local app showing a Cairo street map, matching marker and list selection, café details and a confirmed favorite](docs/portfolio/walkthrough.gif)

*Recorded local application.* A reader selects a marker in Zamalek, opens the matching fictional Lantern Reading Room entry and saves it to favorites.

![Desktop discovery and the mobile map with nearby results](docs/portfolio/discovery-pair.webp)

*Desktop map and mobile results sheet.* Map and mapped catalogue data © OpenStreetMap contributors. [Attribution](https://www.openstreetmap.org/copyright) · [Complete screenshot gallery](docs/portfolio/gallery.md)

## Technology Stack

### Frontend Engineering

<img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/react/react-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;React &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/typescript/typescript-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;TypeScript &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/tailwindcss/tailwindcss-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;Tailwind&nbsp;CSS

Next.js 16 App Router and React 19 render the pages. TypeScript defines the contracts shared by the UI and Route Handlers. Tailwind CSS and project styles adapt the layout to phones and desktops. Leaflet keeps street-map markers and catalogue rows in sync.

### Backend Engineering

<img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/python/python-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;Python &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/fastapi/fastapi-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;FastAPI

FastAPI on Python 3.12 serves the REST API. Pydantic validates requests and responses. SQLAlchemy 2, GeoAlchemy2 and psycopg handle persistence and spatial queries. Alembic versions the schema.

### Database and Infrastructure

<img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/postgresql/postgresql-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;PostgreSQL &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/redis/redis-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;Redis &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/docker/docker-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;Docker

PostgreSQL stores the catalogue and account records. PostGIS indexes café locations and measures distances. Redis shares rate-limit counters across workers. Docker Compose starts the containerized API and data services on the local machine.

### Authentication and Security

**JWT access tokens · Argon2id password hashing · Session-bound CSRF protection**

The web proxy keeps credentials in HttpOnly cookies and validates request origins. Refresh-token rotation and replay detection operate per session family. Separate migration and runtime database roles limit what the API can change.

### Testing and Code Quality

<img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/pytest/pytest-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;pytest &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/playwright/playwright-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;Playwright &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/eslint/eslint-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;ESLint

pytest exercises the API against isolated datastores. The Node.js test runner covers web units, and Playwright drives Chromium journeys. Ruff checks Python lint and formatting, strict mypy checks Python types, and ESLint and TypeScript check the web code. Lighthouse supplied the historical mobile measurements below.

### Development Tooling and CI

<img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/git/git-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;Git &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/githubactions/githubactions-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;GitHub&nbsp;Actions &ensp; <img src="https://raw.githubusercontent.com/devicons/devicon/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/icons/npm/npm-original.svg" width="32" height="32" align="absmiddle" alt="">&nbsp;npm

Git tracks the monorepo on GitHub. GitHub Actions runs independent API and web workflows. uv installs the locked Python environment, and npm installs the locked frontend dependencies.

Technology marks identify the projects used here and belong to their respective owners. [Devicon artwork and license](https://github.com/devicons/devicon/blob/54cfe13ac10eaa1ef817a343ab0a9437eb3c2e08/LICENSE)

## System Architecture

![System architecture showing the browser, Next.js proxy, FastAPI, PostgreSQL with PostGIS, and Redis](docs/portfolio/architecture.png)

The browser calls same-origin Next.js Route Handlers. The server-side proxy validates the request and calls a fixed FastAPI origin. API routers validate inputs, services coordinate business rules and transactions, and repositories query PostgreSQL/PostGIS. Redis applies shared quotas before protected operations.

The web process runs on the host. Docker Compose runs FastAPI, PostgreSQL/PostGIS and Redis. Only the API publishes a container port, bound to loopback. The browser loads OpenStreetMap tiles directly. Optional Google Places enrichment stays disabled in the demo. [Architecture decisions](docs/architecture.md)

## Database Design

![Entity relationships among users, cafes, favorites, reviews and refresh_sessions](docs/portfolio/database.png)

| Table | Integrity rule |
| --- | --- |
| `users` | UUID primary key and unique email. Account responses omit the password hash. |
| `cafes` | UUID primary key. The GiST index covers `location`, a `geography(Point, 4326)` stored in longitude–latitude order. Optional catalogue ratings and prices can be null. |
| `favorites` | The composite primary key on `(user_id, cafe_id)` references both parents and prevents duplicate saves. |
| `reviews` | A UUID identifies each review. A unique user–café pair prevents concurrent duplicate submissions. A database check bounds ratings to 1–5. Updates and deletes include the owner in the query. |
| `refresh_sessions` | Each session family references a user and stores a credential digest and expiry. Refresh locks the family row and commits the replacement digest in one transaction. |

[SQLAlchemy models](apps/api/app/models) · [Alembic migrations](apps/api/migrations/versions)

## API Reference

These are FastAPI paths. Browser clients use the same-origin web handlers. **Bearer** means a valid access token. Refresh and logout take the refresh token in the JSON body.

| Method | Path | Purpose | Access |
| --- | --- | --- | --- |
| POST | `/users/register` | Create an account | Public |
| POST | `/auth/login` | Issue a token pair | Email and password |
| POST | `/auth/refresh` | Rotate the token pair | Refresh token |
| POST | `/auth/logout` | Revoke the session family | Refresh token |
| GET | `/me` | Read the current profile | Bearer |
| GET | `/cafes/nearby` | Search by latitude, longitude and radius in metres | Public |
| GET | `/cafes/search` | Filter, sort and page through the catalogue | Public |
| GET | `/cafes/{id}` | Read café details | Public |
| GET | `/favorites` | List saved cafés | Bearer |
| PUT, DELETE | `/favorites/{cafe_id}` | Save or remove a favorite | Bearer |
| GET | `/cafes/{cafe_id}/reviews` | Read reviews and the community aggregate | Public |
| POST | `/cafes/{cafe_id}/reviews` | Publish a review | Bearer |
| GET | `/cafes/{cafe_id}/reviews/mine` | Retrieve the caller’s review | Bearer |
| PUT, DELETE | `/cafes/{cafe_id}/reviews/{review_id}` | Replace or delete a review | Owner’s bearer token |
| GET | `/health` | Check process liveness | Public |
| GET | `/ready` | Check serving readiness | Public |

[API contracts and examples](apps/api/README.md) · [Local interactive OpenAPI documentation](http://127.0.0.1:8322/docs)

## Engineering Highlights

- **Spatial queries with stable pages.** An index-compatible `ST_DWithin` predicate narrows the candidate set. `ST_Distance` computes spheroidal distance, and the café ID breaks distance ties. Results represent geographic distance in metres. [Catalogue repository](apps/api/app/repositories/cafes.py)
- **Consistent writes and reads.** Services own transaction boundaries, including commit and rollback. Database constraints arbitrate concurrent writes. A review page reads its rows and rating summary from the same snapshot, so the two agree. [Service layer](apps/api/app/services)
- **A server-side session boundary.** Host-only HttpOnly cookies keep tokens out of browser JavaScript. The proxy checks origin and CSRF on protected mutations. Replaying an old refresh token revokes its family. An issued access token can remain valid until expiry. [Web integration](apps/web/README.md)
- **Measured rate-limit behavior.** Redis evaluates applicable quotas atomically. Exhausted quotas return 429 with `Retry-After`; unavailable protection returns 503. The API defaults to a 250 ms admission deadline. Docker Desktop trials justified 500 ms for the loopback launcher, trading a longer wait during outages for fewer rejected healthy requests. [Timing trials](docs/t26-remediation.md)
- **Reproducible privileges and verification.** The launcher migrates with a separate database identity, checks the runtime grants and seeds idempotently. API CI verifies the backend against PostGIS and Redis. Web CI separately checks types, tests the production build and exercises the browser interface. [Launcher](deploy/local_portfolio.py) · [Workflows](.github/workflows)

## Project Structure

```text
apps/
  api/
    app/main.py            FastAPI application factory
    app/routers/           HTTP endpoints and request dependencies
    app/services/          Business rules and transaction ownership
    app/repositories/      Persistence and spatial queries
    app/models/            SQLAlchemy tables
    migrations/versions/   Alembic revisions
    tests/                 API and datastore integration tests
  web/
    src/app/               Next.js pages and same-origin Route Handlers
    src/features/          Discovery, catalogue and account interfaces
    src/server/            Server-only API and session handling
    tests/                 Unit, Chromium and live seeded tests
deploy/                    Local launcher, Compose file and database grants
docs/                      Architecture, verification and deployment records
  portfolio/               Walkthrough, screenshots and diagram sources
.github/workflows/         Independent API and web checks
```

## Getting Started

Use Git, Docker Desktop or Docker Engine with Compose v2, Python 3, and Node.js 24 with npm. The images target Linux amd64; ARM hosts need emulation. Allow network access for the initial downloads. **Keep this demo on loopback and off public tunnels.**

From PowerShell:

```powershell
git clone https://github.com/youssef-011/cafe-finder.git
Set-Location cafe-finder
python deploy/local_portfolio.py
```

The launcher creates the ignored `.env.portfolio` with random local credentials, applies migrations and seeds the catalogue. Keep that file with the persistent volumes. A second launch preserves existing data. In the same terminal:

```powershell
Set-Location apps/web
$env:CAFE_FINDER_API_ORIGIN = 'http://127.0.0.1:8322'
$env:CAFE_FINDER_WEB_ORIGIN = 'http://127.0.0.1:3000'
npm ci
npm run build
npm run start -- --hostname 127.0.0.1 --port 3000
```

Open [the local app](http://127.0.0.1:3000). The API exposes [readiness](http://127.0.0.1:8322/ready) and [interactive documentation](http://127.0.0.1:8322/docs). No Google key or billing account is needed. Stop the web server with Ctrl+C, then stop Compose from the repository root:

```powershell
Set-Location ../..
docker compose --env-file .env.portfolio -f deploy/compose.portfolio.yaml stop
```

[Local setup and troubleshooting](docs/local-portfolio.md) · [Launcher and database grants](deploy) · [API workspace](apps/api) · [Web workspace](apps/web)

## Testing and Quality Assurance

| Historical local release suite | Result |
| --- | ---: |
| Linux backend with isolated PostGIS and Redis | 183 passed |
| Frontend unit | 17 passed |
| Production Chromium | 16 passed |
| Live seeded browser | 5/5 in each of three consecutive runs |

**221 distinct test cases, 231 successful executions** including repeats. The three live runs recorded zero Redis limiter failures. Release verification also covered clean startup, migrations, repeat seeding, restart persistence, graceful shutdown, actual map tiles and the unavailable-map fallback. The scoped secret scan found zero issues. [Backend test instructions](apps/api/README.md) · [Web test instructions](apps/web/README.md) · [Local verification record](docs/local-portfolio.md)

Both workflows passed on the final portfolio release, `c913ba7`. [API CI run](https://github.com/youssef-011/cafe-finder/actions/runs/48916856265) · [Web CI run](https://github.com/youssef-011/cafe-finder/actions/runs/48916856235)

Historical T25 Lighthouse measurements on the local production build recorded median mobile performance of **89 on home** and **91 on café detail**. Recorded scores were **100 for accessibility, 96 for best practices and 100 for SEO**. The home median was accepted below the target of 90. [Measurement record](docs/frontend-readiness.md)

## Known Limitations

- **Local delivery only.** Public hosting is deferred under the zero-cost budget. Cloud topology, production Redis reliability under contention and repository protection remain open.
- **Image findings.** Scans recorded 47 high findings for the API, 27 critical and 315 high for PostGIS, and seven high for the demo Redis image. The corrected Redis candidate was assessed separately. [Image evidence](docs/t26-remediation.md) · [Production gates](docs/production-readiness.md)
- **Accessibility and live data.** Physical-device and screen-reader verification remain open. Google Places enrichment is disabled, and the seeded catalogue has no linked Google place IDs.

## Roadmap

1. Resolve image findings and verify latency, connection budgets and recovery on a private deployment topology before considering public hosting.
2. Test map selection, filters and mixed-direction place names with Cairo readers on physical devices and screen readers. Use those findings to guide Arabic localization and right-to-left layouts.
3. Expand the catalogue with traceable source data. Revisit live enrichment after billing, quotas, attribution and storage rules have been reviewed.

## Data Sources and Attribution

The seed covers Zamalek, Downtown, Maadi, Heliopolis and Nasr City. **24 cafés** come from a dated OpenStreetMap snapshot licensed under ODbL 1.0. **10 fictional cafés and six explicitly fictional seeded reviews** provide repeatable demo scenarios. Mapped records leave unknown prices and ratings unset. The editorial café scene is illustrative. Bundled fonts carry their own license files. [Source snapshot](apps/api/app/seed_data/cairo_osm.json) · [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) · [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) · [Seed provenance](apps/api/README.md#cairo-demonstration-seed) · [Font licenses](apps/web/src/app/fonts)

## Author

Maintained by [youssef-011](https://github.com/youssef-011).
