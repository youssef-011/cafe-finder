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

## Authentication and favorites

Register at `/register` with an email and a 15–128 character password. Registration leads to a separate sign-in. The account and favorites pages verify the current user through `/api/me`. Saving a café or writing a review while signed out returns the visitor to the café after authentication. Return destinations are limited to known internal routes. Favorites are paginated and scoped by FastAPI to the authenticated account.

Same-origin handlers under `/api/auth` send credentials only to fixed upstream paths. Login consumes the JWT pair on the server. Host-only Secure, HttpOnly, SameSite=Lax cookies expire with the upstream tokens. The access cookie covers the site and the refresh cookie covers only `/api/auth/refresh`. Use HTTPS in deployment or a secure loopback context for development. Configure the exact browser origin including its port.

Every unsafe handler checks the configured origin. Same-origin reads supply a CSRF proof bound to the access credential for authenticated writes, or to the refresh credential for refresh and sign-out. Responses use no-store. A session lookup shares in-flight work within a tab, checks the current user before refreshing, and allows one refresh attempt. Web Locks serialize refresh, sign-in and sign-out across supporting tabs. Browsers without Web Locks coordinate session lookup within each tab only. Favorites and review submissions require a server-issued access credential and are never replayed automatically.

Sign-out revokes the refresh family before clearing both cookies. A transient failure preserves the cookies so the reader can retry. Existing access tokens expire at their original deadline. Provider verification and production Redis reliability remain [deployment gates](../../docs/architecture.md#mandatory-t26-pre-deployment-gates).

For the live browser test, run an isolated seeded FastAPI instance at 127.0.0.1:8322 with fresh JWT and Redis rate-limit secrets. After the production build, run `npm exec -- playwright test --config playwright.live.config.ts` from apps/web. It creates a unique demo account and exercises the real proxy, cookies, favorites, refresh and logout. Temporary screenshots are written to the system temp directory.

## Nearby discovery

For populated results, initialize the [isolated Cairo demo catalogue](../api/README.md#initialize-a-separate-demo-environment) and point `CAFE_FINDER_API_ORIGIN` at that FastAPI process. Open the home page and choose **Explore cafes**. The initial search covers 3 km around Zamalek. Choose another district or radius, request device location explicitly, or pan the map and select **Search this area**. Moving the map alone makes no catalogue request. Nearby uses the database distance order and server-provided next offset, eight cafes per page. Pin numbers correspond to the rows on the current page.

Leaflet draws the search circle and markers. Street tiles come directly from OpenStreetMap. Tile requests reveal the displayed area and the browser IP to the tile service. Zoom in or use the list to distinguish close markers. Attribution stays visible on the map and in list mode. Verify production tile capacity and the [tile usage policy](https://operations.osmfoundation.org/policies/tiles/) before deployment. No Google requests are involved. Fictional records carry a visible label. The phone sheet expands to a full list with a button, and the list remains usable during a map outage.

## Cafe details and reviews

Choose **View details** on a nearby row or open `/cafes/{uuid}`. The public detail and reviews handlers accept a cafe UUID and call the local catalogue. Reviews retain the API order and page in groups of ten. The community average covers every review for the cafe. Catalogue rating and price remain unknown when absent. Seeded review comments include their fictional provenance.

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

## Motion and keyboard interaction

Navigation brings the new page into view over 150 ms while the masthead stays in place.
Nearby results enter in reading order at 20 ms intervals, capped at a 100 ms delay.
On phones the list settles over 280 ms when a reader switches between map and full list.
The toggle retains keyboard focus. All three effects use CSS and respect the system
reduced-motion preference. Links and controls work immediately in either mode.

## T25 visual review

Markers within a 46 CSS pixel square around an existing marker share one control at the current zoom. Its count opens a native modal listing every member in nearby order. Enter, Space and pointer activation work, Escape dismisses the chooser, and selecting a café highlights its row and its group. Identical coordinates remain selectable at maximum zoom. The map uses the existing unmodified OpenStreetMap raster tiles and linked attribution. The review composer uses a native 1–5 radio group. Cancel discards only the local draft and returns focus to Write a review.

The technical status control is available at `/status`. The homepage and public detail pages are indexable. Authentication, account, favorites and diagnostics request no indexing. The file-based Open Graph image is 1200 × 630. Configure the public web origin before deployment and verify the generated image URL there. No canonical production URL has been assigned.

### Catalogue search and reviews

Open `/search` or follow Search in the masthead. Supply a case-insensitive café name prefix (2–100 characters), an exact tag, or both. Optional price level and minimum rating apply to the catalogue. Sort by name ascending or catalogue rating descending. The form starts a new search with eight results per page. Query parameters preserve applied filters, order and offset when sharing, reloading or navigating back. The public same-origin handler calls only `GET /cafes/search`. Nearby discovery keeps its independent distance order.

Café details retrieve the signed-in reader's review through `GET /api/auth/review?id={cafe_id}`. The private handler forwards a Bearer credential to the fixed FastAPI owner lookup. An owner can replace the rating and comment or confirm deletion. Other readers see public review content without account identifiers. Successful mutations refresh the public thread, aggregate and private ownership state. Mutations require the configured exact origin and a session-bound CSRF proof.
