![Cafe Finder. Find your kind of café. Neighbourhood discovery in Cairo.](docs/portfolio/cover.webp)

Cafe Finder is a location-aware café discovery platform for Cairo, designed to help people find the right place to work, meet, or unwind. Explore places within a chosen radius, narrow the catalogue to a particular price or amenity, and keep a shortlist for later. The **[recorded demo](#from-a-map-pin-to-a-favorite)** and **[local setup](#run-locally)** are available now. Public hosting is deferred under a $0 budget.

[![API CI](https://github.com/youssef-011/cafe-finder/actions/workflows/api-ci.yml/badge.svg?branch=main)](https://github.com/youssef-011/cafe-finder/actions/workflows/api-ci.yml) [![Web CI](https://github.com/youssef-011/cafe-finder/actions/workflows/web-ci.yml/badge.svg?branch=main)](https://github.com/youssef-011/cafe-finder/actions/workflows/web-ci.yml)

## From a map pin to a favorite

From the landing page, a signed-in reader opens nearby discovery in Zamalek. Selecting a marker highlights the matching list entry for Lantern Reading Room, a fictional demo café. The reader opens its details and saves it to favorites. Street tiles and mapped data © OpenStreetMap contributors. [Attribution](https://www.openstreetmap.org/copyright) · [Static gallery](docs/portfolio/gallery.md)

![Recorded local app showing a Cairo street map, matching marker and list selection, café details and a confirmed favorite](docs/portfolio/walkthrough.gif)

## Two ways to find a place

**Nearby** answers “what is around here?” Pick a Cairo district or share a location. Pins and rows share a selection. Results are ordered by distance in metres. On a phone, the map gives way to a full list, which remains usable when street tiles are unavailable. Distances are measured over the earth’s surface; walking routes and travel times are outside this release.

![Desktop discovery and the mobile map with nearby results](docs/portfolio/discovery-pair.webp)

Map and mapped catalogue data © OpenStreetMap contributors. [Attribution](https://www.openstreetmap.org/copyright)

**Catalogue search** answers “what suits this visit?” Combine a name prefix, an exact tag, a minimum catalogue rating and a price level. Filters, sorting and pagination survive a shared URL. Missing prices and ratings stay unlisted. Signed-in readers can save a café and create, edit or delete their own review. The community average and count update separately from the catalogue rating. [Search, favorites and review screens](docs/portfolio/gallery.md)

## Inside the application

![System architecture showing the browser, Next.js proxy, FastAPI, PostgreSQL with PostGIS, and Redis](docs/portfolio/architecture.png)

| Component | Responsibility |
| --- | --- |
| Next.js App Router, TypeScript, Leaflet | Render the catalogue and map. Same-origin Route Handlers validate browser requests and call a fixed FastAPI upstream. |
| FastAPI, Python 3.12, SQLAlchemy, Alembic | Routers validate contracts, services own business rules and transactions, and repositories issue database queries. |
| PostgreSQL, PostGIS | Filter a geography point with indexed `ST_DWithin`, then sort by `ST_Distance` and a stable tie-breaker. |
| Redis | Admit requests atomically against shared quotas. A denial returns 429 with a retry interval. An unavailable limiter returns 503. |

The web process runs on the host. Docker Compose runs the API and both data services. Only the API publishes a host port, bound to loopback. Optional Google Places enrichment stays disabled. [Architecture notes](docs/architecture.md) · [API contracts](apps/api/README.md) · [Web integration](apps/web/README.md)

### Account and catalogue data

![Entity relationships among users, cafes, favorites, reviews and refresh_sessions](docs/portfolio/database.png)

A composite primary key makes a favorite unique to one user and café. A separate unique constraint enforces one review per user per café, including concurrent submissions. Ownership is checked at the database boundary. Public reviews omit the reviewer’s email. Catalogue locations use longitude then latitude with SRID 4326. [Models](apps/api/app/models) · [Migrations](apps/api/migrations/versions)

### Security and reliability decisions

- **Browser sessions.** The proxy keeps tokens in host-only HttpOnly cookies. Mutations validate the origin and a session-bound CSRF token. Refresh rotates a credential under a database row lock. Replay revokes the affected session family. Logout revokes the current family server-side; an already-issued access token lasts until expiry.
- **Database privileges.** The launcher separates schema migration from runtime access and checks the runtime role after startup. The API runs unprivileged with a read-only root filesystem.
- **A bounded local Redis budget.** The API defaults to 250 ms per admission. The loopback launcher uses 500 ms after measured Docker Desktop stalls exceeded the default. Atomic enforcement, bounded pools and fail-closed behavior remain in place. The longer wait trades local availability for slower failure reporting during an outage. [Measurements and failed trials](docs/t26-remediation.md)

## Verification

Both workflows passed on the [verified local release](https://github.com/youssef-011/cafe-finder/commit/d2e0f0f159b0ba44d9d24d854a97abdff3f9763f). [API run](https://github.com/youssef-011/cafe-finder/actions/runs/48914235966) · [Web run](https://github.com/youssef-011/cafe-finder/actions/runs/48914235938)

| Local suite | Passed |
| --- | ---: |
| Linux backend with isolated PostGIS and Redis | 183 |
| Frontend unit | 17 |
| Production Chromium | 16 |
| Live seeded browser | 5/5 in each of three consecutive runs |

That is **221 distinct cases and 231 successful executions** including repeats. The three live runs recorded zero Redis limiter failures. Release checks also verified clean startup, migrations, idempotent seeding, restart persistence, graceful shutdown, actual street tiles and the unavailable-map fallback. The scoped secret scan had zero findings.

Historical T25 Lighthouse measurements on the local production build recorded median mobile performance of **89 on home** and **91 on café detail**. The recorded accessibility, best-practices and SEO scores were 100, 96 and 100. The home score was accepted below the target of 90. Hands-on screen-reader and physical-device checks remain open. [Measurement record](docs/frontend-readiness.md)

## Run locally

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

## Data and attribution

The 34-place seed spans Zamalek, Downtown, Maadi, Heliopolis and Nasr City. **24 mapped cafés** come from a dated OpenStreetMap snapshot under ODbL 1.0. **10 fictional cafés** support repeatable demonstrations, including six explicitly fictional seeded reviews. The editorial image is illustrative. Mapped business details may change. The local catalogue contains no Google place IDs. [Licensed snapshot](apps/api/app/seed_data/cairo_osm.json) · [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) · [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) · [Seed provenance](apps/api/README.md#cairo-demonstration-seed)

## What I would build next

1. **Prove a deployment topology.** Address the API, PostGIS and demo Redis image findings, measure limiter behavior under contention on the intended infrastructure, and verify backup and restore there. The patched Redis candidate was evaluated separately. Public hosting and repository protection remain deferred. [Production gates](docs/production-readiness.md)
2. **Test discovery with Cairo readers.** Prioritize physical-device and screen-reader sessions around map selection, filters and Arabic place names. Use those results to guide full Arabic localization and right-to-left layouts.
3. **Broaden catalogue coverage.** Refresh independently sourced place data with traceable provenance. Consider live enrichment only after explicit review of billing, quotas, attribution and permitted storage.

Maintained by [youssef-011](https://github.com/youssef-011). Dataset and bundled font terms apply to their respective assets. [Font licenses](apps/web/src/app/fonts)
