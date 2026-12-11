# Web app

Cafe Finder uses Next.js App Router, React, strict TypeScript, and Tailwind. The shell follows the [approved Urban Coffee Editorial direction](../../docs/design-decisions.md). The [design system](../../DESIGN.md) defines its tokens and accessible states.

## Run locally

Use Node.js 24 LTS and npm. From `apps/web`, run `npm ci`, copy `.env.example` to the ignored `.env.local`, and run `npm run dev`. Open `http://localhost:3000`. Start FastAPI by following the [API setup](../api/README.md) to use the nearby screen and service-status control. FastAPI liveness works independently of PostgreSQL and Redis.

| Server environment variable | Local example | Purpose |
| --- | --- | --- |
| `CAFE_FINDER_API_ORIGIN` | `http://127.0.0.1:8000` | Fixed FastAPI origin. HTTPS is required outside loopback. Paths, credentials, and query strings are rejected. |
| `CAFE_FINDER_WEB_ORIGIN` | `http://localhost:3000` | Exact browser origin accepted for unsafe requests. |

Keep both variables server-only. Neither belongs under `NEXT_PUBLIC_*`. Use an explicit environment configuration for each deployment.

## Boundaries

| Directory | Responsibility |
| --- | --- |
| `src/app` | App Router routes, layout, local assets, and global design tokens |
| `src/components` | Shared semantic UI primitives |
| `src/features` | User-facing feature code. The service check is interactive and hydrated on the client. The surrounding shell is server-rendered. |
| `src/api` | Typed transport and response decoders safe to import on either side |
| `src/server` | Server-only configuration, session policy, and FastAPI transport |

Fraunces and Manrope are self-hosted using `next/font/local`. The CSS loads a separate Noto Sans Arabic subset when Arabic content requires it. The font files and corresponding SIL Open Font License notices are in `src/app/fonts`. The hero is a generated illustration of a fictional cafe and visibly labeled as such. It serves the shell and is separate from T18 reference boards and eventual portfolio assets.

## Same-origin API

The proxy accepts `GET` and `HEAD` for `/api/health`, `/api/me`, `/api/nearby`, `/api/detail`, and `/api/reviews`. Requests to `/api/me` require the access cookie. The proxy constructs the corresponding Bearer header on the server. A fixed route table maps requests to FastAPI, with a three-second deadline and no automatic retries. Nearby accepts named latitude (`lat`), longitude (`lng`), radius in meters, and optional limit and offset. Detail accepts a UUID in `id`. Reviews accepts that UUID and optional bounded `limit` and `offset`. Health and profile reject query parameters. The proxy refuses redirects and forwards only JSON requests, never browser-supplied identity or forwarding headers.

Responses preserve application status codes, JSON error details, `Retry-After`, `WWW-Authenticate`, and `Allow` as applicable. Responses are `no-store` and no-content responses have no body. Missing configuration and network failures return a sanitized `503`. A backend quota denial stays `429`. The interface asks the user to retry after the indicated wait and keeps rate limits distinct from an outage.

The server defines host-only `HttpOnly`, `Secure`, `SameSite=Lax` cookie settings. Access uses a `__Host-` cookie with root path, and refresh uses a `__Secure-` cookie scoped to `/api/auth/refresh`. Unsafe handlers verify the configured origin and bind the `X-CSRF-Token` to the current access cookie when authenticated. T22 owns credential submission, token storage, access-cookie replacement at refresh, session-bound CSRF delivery and refresh protection, and logout. Account mutations must require a validated session in addition to the origin and CSRF checks. See the [proxy architecture and deployment gates](../../docs/architecture.md#same-origin-browser-integration).

## Nearby discovery

For populated results, initialize the [isolated Cairo demo catalogue](../api/README.md#initialize-a-separate-demo-environment) and point `CAFE_FINDER_API_ORIGIN` at that FastAPI process. Open the home page and choose **Explore cafes**. The initial search covers 3 km around Zamalek. Choose another district or radius, request device location explicitly, or pan the map and select **Search this area**. Moving the map alone makes no catalogue request. Nearby uses the database distance order and server-provided next offset, eight cafes per page. Pin numbers correspond to the rows on the current page.

Leaflet draws the search circle and markers. Street tiles come directly from OpenStreetMap. Tile requests reveal the displayed area and the browser IP to the tile service. Zoom in or use the list to distinguish close markers. Attribution stays visible on the map and in list mode. Verify production tile capacity and the [tile usage policy](https://operations.osmfoundation.org/policies/tiles/) before deployment. No Google requests are involved. Fictional records carry a visible label. The phone sheet expands to a full list with a button, and the list remains usable during a map outage.

## Cafe details and reviews

Choose **View details** on a nearby row or open `/cafes/{uuid}`. The public detail and reviews handlers accept a cafe UUID and call the local catalogue. Reviews retain the API order and page in groups of ten. The community average covers every review for the cafe. Catalogue rating and price remain unknown when absent. Seeded review comments include their fictional provenance. Account workflows belong to T22.

T19 and T20 passed both workflows on correction commit `4a26058`. The [T26 deployment gates](../../docs/architecture.md#mandatory-t26-pre-deployment-gates) remain open.

## Verification

```sh
npm ci
npm run lint
npm run typecheck
npm test
npm run build
npm exec -- playwright install chromium
npm run test:browser
```

The browser suite starts the production shell on loopback. It covers reflow at 360, 768, and 1280 px, keyboard access, visible focus, reduced motion, computed contrast, actual local font requests and Arabic shaping, and status feedback. The service-status UI scenarios use mocked responses. The unit suite covers the server transport and session boundary. To use an existing supported Chrome installation for local browser checks, set `PLAYWRIGHT_CHANNEL=chrome`.
