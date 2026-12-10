# Backend architecture

Cafe Finder serves a local cafe catalogue, with optional live Google Places enrichment on linked records. The [API guide](../apps/api/README.md) covers setup, contracts, and verification. The frontend will consume this API.

```mermaid
flowchart LR
    Client["API client"] --> API["FastAPI routes and Pydantic schemas"]
    API --> Shield["Client and account quota checks"]
    Shield --> Redis["Redis rate counters"]
    API --> Services["Application services and transaction boundaries"]
    Services --> Auth["Argon2id and JWT verification"]
    Services --> Repos["SQLAlchemy repositories"]
    Repos --> Pg["PostgreSQL and PostGIS"]
    Services --> Places["Optional Places API (New) client"]
    Places --> Google["Google Place Details"]
    Places -.->|ID resolution only| Cache["Redis place IDs"]
    Alembic["Alembic migrations and offline demo seed"] --> Pg
```

## Decisions

| Area | Implemented design |
| --- | --- |
| Request handling | Routers validate input and translate errors. Services own use cases and persistence boundaries. Repositories issue parameterized SQLAlchemy statements. Structured request events use route templates and omit request inputs and credentials. |
| Application lifecycle | Each application worker owns one lazy SQLAlchemy engine and session factory. Synchronous database and password work runs in the worker pool. Async HTTP and Redis clients reuse pools and close on shutdown, and the engine is disposed. `/health` checks API liveness without external calls. |
| Data integrity | Alembic owns the schema. Mutations use short transactions with rollback and cleanup on failure. The database enforces unique emails, favorite links, one review per user per cafe, and review rating ranges. Foreign keys cascade parent deletion to the corresponding favorite and review rows. |
| Account protection | Argon2id protects passwords and has a separate per-worker concurrency limit. Access and refresh JWTs have distinct audiences and types. Favorites scope operations to the current account. Review updates and deletes include ownership in their SQL predicates. Public reviews omit private account data. |
| Search and ratings | The catalogue uses SRID 4326 geography and a GiST index for radius filtering. PostgreSQL orders nearby results by spheroidal distance. Name and tag indexes support catalogue search. A review page and its app-review aggregate read from the same snapshot. The app-review average is independent of the catalogue rating and Google data. |
| External data | Live Google enrichment is opt-in and billed attempts are checked against both client and deployment quotas before each attempt. The independent catalogue retains optional place IDs and the separate ID-resolution cache stores only IDs. Redis rate counters use atomic Lua admission, expire after fixed windows, and fail closed. |
| Demonstration | The offline, insert-only seed targets a dedicated local database and combines a licensed Cairo OpenStreetMap snapshot with clearly labeled fictional cafes and reviews. CI uses isolated PostGIS and Redis with Google calls mocked. |

## Pending Final Backend Audit

| Item | State at backend completion |
| --- | --- |
| Intermittent Redis concurrency regression | During T15, the local `test_atomic_shared_quotas_and_untrusted_forwarding` returned `503` on a request expected to return `429`. A clean full local rerun and T15 CI passed. The first T16 full local run failed the same test with one successful admission instead of the expected three. That assertion did not record the rejected statuses. A second full local run on fresh isolated services passed all 176 tests. The cause remains unconfirmed. Review connection setup and the Redis deadline under concurrent load. |
| Database least privilege | The local and test setups use database-owner roles. Define separate migration and runtime roles, grants, and deployment procedures. |
| GitHub branch protection | Confirm rules for `main`, required checks, and review gates. |
| JWT refresh lifecycle | A valid refresh token can be reused until expiry. Rotation, per-token revocation, and session-wide invalidation remain unimplemented. |
| Redis outage and distributed abuse | Protected operations return `503` while Redis checks fail. Client-address login and refresh quotas can be bypassed by spreading attempts across addresses. Assess availability, edge controls, and behavior under failover and counter loss. |
| Live Google integration | Tests mock upstream requests. Verify a live linked cafe with an approved billing account, key restrictions, quotas, budget alerts, and applicable storage and display terms. |
| Seed provider links | Every seeded `google_place_id` is null, so the demo exercises the local catalogue and the unlinked enrichment response. |
| OpenStreetMap licensing | Preserve visible attribution and access to the ODbL snapshot in future public displays and derived data distributions. The snapshot is community-maintained. |
| Query performance | Benchmark exact spatial distance ordering after radius filtering and per-cafe review aggregation under realistic volume. Offset pagination can require reading skipped rows and can shift while rows change. |

## Redis stabilization evidence

The audit reproduced a cold-pool failure and separately showed that delaying connection establishment can produce `503` before Redis executes the quota script. During stabilization, three isolated rounds of cold, warm, reconnect, and outage-recovery checks passed. In a separate instrumented round, maximum checkout times were 102 ms cold, 4.4 ms warm, and 101 ms after disconnect.

Two full stabilization runs with additional warm and reconnect stress cases failed the warm case. The first returned `{429: 15, 503: 5}` and the second returned `{200: 2, 429: 17, 503: 1}`. All six errors were command-phase deadline timeouts. Checkout took at most 0.05 ms. The warm and forced-reconnect bursts were diagnostic experiments. The checked-in suite retains the original 20-request burst and outage-recovery tests with their original assertions and adds diagnostics. The evidence confirms a failure after checkout even with pre-opened sockets. The source of the command delay and the trigger for the earlier failures remain unresolved. Startup warm-up was deferred. Redis reliability remains a public deployment gate.

The first T19 local regression run reproduced the original burst failure on the unchanged backend. It recorded `{200: 3, 429: 16, 503: 1}` and a connection-establishment deadline after about 258 ms. A controlled rerun on fresh isolated services passed all 179 tests. The deployment gate remains open.

## Same-origin browser integration

Use Next.js Route Handlers as the browser-facing API boundary. The browser sends requests to relative `/api` routes on the web origin. A server-only upstream URL points to FastAPI. FastAPI retains endpoint validation, JWT verification, ownership checks, and quotas. A same-origin browser flow needs no wildcard CORS. [Next.js backend-for-frontend guide](https://nextjs.org/docs/app/guides/backend-for-frontend)

| Frontend task | Integration requirements |
| --- | --- |
| T19 | Add an explicit route and method allowlist. Build upstream URLs from a fixed server-only base, route templates, and validated parameters. Set an upstream deadline, disable shared caching for authentication, account data, writes, and live enrichment, and avoid automatic retries for writes or authentication. Preserve API error JSON, status, `Retry-After`, `WWW-Authenticate`, and applicable `Cache-Control`. Keep `204` responses empty. The proxy and upstream must avoid logging tokens, credentials, or request bodies. |
| T20–T21 | Send nearby, search, details, and review requests through the same origin. Handle empty pages, `429` wait times, and `503` separately. Use the local catalogue for discovery. Treat comments as text and show data-origin labels and required attribution. |
| T22 | Forward login credentials to `POST /auth/login` over TLS. At the proxy, consume the JWT response and set host-only `HttpOnly`, `Secure`, `SameSite=Lax` cookies for the access and refresh credentials. Return a session result to the browser without JWTs. For upstream routes that require authentication, construct `Authorization: Bearer …` from the access cookie. The proxy refresh route reads the refresh cookie and sends it as JSON to `POST /auth/refresh`, then replaces the access cookie. Keep refresh cookies narrowly scoped where practical, clear credentials on logout, and prevent simultaneous refresh loops. Cookie clearing alone does not revoke the upstream refresh token. Verify login, refresh, an authenticated call, and `429` with `Retry-After` through the browser-facing proxy. |

Cookie-backed browser writes need CSRF protection. Require an exact configured web origin for unsafe methods, including login, refresh, and logout, reject a missing or mismatched origin, and use a session-bound CSRF token for authenticated mutations. Do not allow state changes on GET. Treat SameSite as an additional control. [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)

The [web foundation](../apps/web/README.md#same-origin-api) implements the health and profile reads and the shared origin, cookie, and CSRF policy. The browser-facing allowlist has no mutation routes. Configure deployment-specific client address forwarding before verifying per-client quota isolation at T26.

Forward allowlisted data only. Do not pass browser cookies, raw authorization headers, `Host`, hop-by-hop headers, or client-supplied forwarding headers to FastAPI. Obtain client identity from the hosting provider's verified edge metadata and overwrite forwarding headers on the upstream hop. Restrict direct FastAPI access and configure Uvicorn to trust only the actual forwarding hops. Without a verified client-address path, requests can share the proxy's quota. T26 must verify isolation and spoof resistance through the actual deployed topology. [Uvicorn proxy configuration](https://uvicorn.dev/settings/)

## Mandatory T26 pre-deployment gates

All items below are open until verified. The local demo and frontend design can proceed independently of public deployment.

- Verify Redis cold-start, burst, outage, and reconnect reliability under the deployment topology. Preserve fail-closed behavior and track unexpected `503` separately from quota denials.
- Separate least-privilege database runtime and migration identities, and verify their grants.
- Patch and scan the exact production container image digests before rollout.
- Verify distributed authentication abuse protection and adopt a registration account-disclosure policy.
- Implement and verify a refresh-token rotation or revocation strategy.
- Verify trusted proxy boundaries and impose request-body size and connection controls at the edge.
- Set database and Redis connection budgets across workers and replicas, including recovery bursts.
- Protect `main` with required CI checks and reconcile the workflow with the direct-push rule in `AGENTS.md`.
- Verify Google billing, quotas, attribution, and storage requirements. Keep live Google enrichment disabled until explicitly approved and verified.
- Preserve visible OpenStreetMap attribution and availability of the applicable ODbL snapshot when publishing the dataset.
- Verify visible synthetic-data labels on demo cafes, ratings, and reviews.
