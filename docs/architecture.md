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
| JWT refresh lifecycle | The original audit found reusable refresh tokens. T26 adds single-use rotation, replay detection and family revocation in PostgreSQL. Already issued access tokens retain their bounded lifetime. |
| Redis outage and distributed abuse | Protected operations return `503` while Redis checks fail. Client-address login and refresh quotas can be bypassed by spreading attempts across addresses. Assess availability, edge controls, and behavior under failover and counter loss. |
| Live Google integration | Tests mock upstream requests. Verify a live linked cafe with an approved billing account, key restrictions, quotas, budget alerts, and applicable storage and display terms. |
| Seed provider links | Every seeded `google_place_id` is null, so the demo exercises the local catalogue and the unlinked enrichment response. |
| OpenStreetMap licensing | Preserve visible attribution and access to the ODbL snapshot in future public displays and derived data distributions. The snapshot is community-maintained. |
| Query performance | Benchmark exact spatial distance ordering after radius filtering and per-cafe review aggregation under realistic volume. Offset pagination can require reading skipped rows and can shift while rows change. |

## Redis stabilization evidence

The audit reproduced a cold-pool failure and separately showed that delaying connection establishment can produce `503` before Redis executes the quota script. During stabilization, three isolated rounds of cold, warm, reconnect, and outage-recovery checks passed. In a separate instrumented round, maximum checkout times were 102 ms cold, 4.4 ms warm, and 101 ms after disconnect.

Two full stabilization runs with additional warm and reconnect stress cases failed the warm case. The first returned `{429: 15, 503: 5}` and the second returned `{200: 2, 429: 17, 503: 1}`. All six errors were command-phase deadline timeouts. Checkout took at most 0.05 ms. The warm and forced-reconnect bursts were diagnostic experiments. The checked-in suite retains the original 20-request burst and outage-recovery tests with their original assertions and adds diagnostics. The evidence confirms a failure after checkout even with pre-opened sockets. The source of the command delay and the trigger for the earlier failures remain unresolved. Startup warm-up was deferred. Redis reliability remains a public deployment gate.

The first T21 local regression run returned 178 passes and one failure in the shared Redis quota burst: 14 responses returned 429 and six returned 503. Two failures hit the connection-establishment deadline and four hit the command deadline (231–267 ms elapsed). A controlled comparison after stopping the demo workload used fresh isolated services and again reported 178 passes and one failure: three 200, sixteen 429, and one 503 from a connection-establishment timeout at 243 ms. Redis reliability remains a T26 deployment gate.

The first T19 local regression run reproduced the original burst failure on the unchanged backend. It recorded `{200: 3, 429: 16, 503: 1}` and a connection-establishment deadline after about 258 ms. A controlled rerun on fresh isolated services passed all 179 tests. The deployment gate remains open.

### T21 bounded deadline experiment

Two independent application instances shared a disposable Redis server on a Windows loopback port published by Docker Desktop. Each burst used 20 requests and a fresh client identity. The cold, reused-pool and forced-disconnect bursts each returned three admissions and seventeen quota denials in all three experiments below. Times are milliseconds, in cold / warm / reconnect order.

| Experiment | Maximum checkout | Maximum event-loop delay |
| --- | --- | --- |
| Original 250 ms total deadline | 180 / 0.2 / 93 | 185 / 80 / 69 |
| Original deadline with cold-burst Python profiling | 215 / 0.5 / 148 | 227 / 114 / 111 |
| Trial 500 ms total deadline, 250 ms socket timeouts | 105 / 0.1 / 70 | 113 / 49 / 53 |

Redis reported 120 script calls averaging 91 microseconds, zero rejected connections and zero evictions across the baseline experiments. A resource snapshot showed 8.1 MiB and 0.64% CPU. The cold Python profile included synchronous filesystem/import and schema construction work. Timing shows meaningful event-loop delay and a large cold checkout cost, but does not isolate Windows networking, Docker forwarding or host scheduling as the cause. Prior Ubuntu CI passed the original test. Each instance owns its pool for its lifespan. The locked Redis client defaults to 100 connections per pool, and the test burst uses ten requests per instance.

The trial gave checkout and execution a combined 500 ms admission budget while preserving 250 ms socket timeouts, zero retries and the pool capacity. A slow admission can hold request resources for up to an additional nominal 250 ms. The Lua script and fail-closed policy are unchanged. The outage/recovery test passed, as did targeted rounds 1–10, including shared quotas, Retry-After and spoofed forwarding. Three consecutive full runs returned 179 passed, 178 passed with one failure, and 179 passed. The middle run returned three 200, sixteen 429 and one 503. Its socket timeout occurred during establishment (270.66 ms of 270.94 ms elapsed), before the new outer deadline. This trial failed the reliability gate. Compare instrumented connection phases on the host-published port and a Linux client on the same container network before changing another timeout. The T26 deployment gate remains open.


### T21 Windows and Linux baseline comparison

The original 250 ms admission and socket deadlines apply. Both clients used CPython 3.12.14, the locked API dependencies, two application lifespans per round, real Redis and a stubbed nearby database read. Each burst issued twenty concurrent requests with a quota of three. Only the client identity changed between cold, warm and forced pool disconnect bursts. Both paths reached the same disposable Redis instance. Windows used its published loopback port. Linux used its numeric bridge address. Windows ran first. Linux dependencies were installed from hash-checked locked wheels and copied into the client filesystem. Windows dependency preparation overlapped with part of the investigation, so host workload was not experimentally held constant.

Per-burst maxima are milliseconds. TCP measures the Redis client socket-opening method, handshake measures Redis initialization, and checkout includes both. Command measures client send through parsed response. Loop lag measures a five-millisecond heartbeat delay. HTTP measures the in-process request end to end. Each maximum may come from a different request. A dash indicates no new connection.

| Client | Round | Pool | 200 / 429 / 503 | TCP | Handshake | Checkout | Command | Loop lag | HTTP |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| windows | 1 | cold | 3 / 17 / 0 | 91.42 | 24.97 | 116.27 | 49.13 | 106.28 | 196.43 |
| windows | 1 | warm | 3 / 17 / 0 | — | — | 0.62 | 86.63 | 84.43 | 103.84 |
| windows | 1 | reconnect | 3 / 17 / 0 | 67.56 | 31.09 | 94.51 | 21.51 | 63.83 | 134.15 |
| windows | 2 | cold | 3 / 16 / 1 | 194.37 | 41.12 | 235.86 | 20.63 | 231.4 | 284.47 |
| windows | 2 | warm | 3 / 17 / 0 | 43.48 | 18.34 | 61.91 | 74.7 | 71.18 | 105.09 |
| windows | 2 | reconnect | 3 / 17 / 0 | 96.65 | 62.17 | 130.79 | 56.52 | 92.36 | 196.04 |
| windows | 3 | cold | 3 / 17 / 0 | 175.83 | 33.68 | 206.04 | 15.22 | 214.32 | 268.9 |
| windows | 3 | warm | 3 / 17 / 0 | — | — | 0.25 | 86.52 | 84.56 | 106.96 |
| windows | 3 | reconnect | 3 / 17 / 0 | 105.27 | 38.05 | 139.32 | 28.41 | 100.27 | 178.59 |
| windows | 4 | cold | 1 / 14 / 5 | 218.08 | 86.08 | 250.04 | 25.14 | 236.65 | 289.19 |
| windows | 4 | warm | 3 / 17 / 0 | 148.22 | 13.71 | 162.06 | 164.75 | 163.56 | 194.91 |
| windows | 4 | reconnect | 3 / 17 / 0 | 73.96 | 17.59 | 91.3 | 10.41 | 69.56 | 116.56 |
| windows | 5 | cold | 3 / 17 / 0 | 112.93 | 31.36 | 139.04 | 19.37 | 120.64 | 174.73 |
| windows | 5 | warm | 3 / 17 / 0 | — | — | 0.16 | 65.41 | 62.6 | 81.54 |
| windows | 5 | reconnect | 3 / 17 / 0 | 89.94 | 22.52 | 112.59 | 10.14 | 85.87 | 142.62 |
| linux | 1 | cold | 3 / 17 / 0 | 50.56 | 6.6 | 58.53 | 78.13 | 74.77 | 165.89 |
| linux | 1 | warm | 3 / 17 / 0 | — | — | 0.27 | 27.07 | 27.96 | 37.48 |
| linux | 1 | reconnect | 3 / 17 / 0 | 27.55 | 4.98 | 32.59 | 5.4 | 23.43 | 46.69 |
| linux | 2 | cold | 3 / 17 / 0 | 39.2 | 7.27 | 46.83 | 5.07 | 50.07 | 77.26 |
| linux | 2 | warm | 3 / 17 / 0 | — | — | 0.13 | 18.03 | 19.41 | 29.68 |
| linux | 2 | reconnect | 3 / 17 / 0 | 25.48 | 9.41 | 34.95 | 6.01 | 22.01 | 54.11 |
| linux | 3 | cold | 3 / 17 / 0 | 47.89 | 8.3 | 56.47 | 4.81 | 59.85 | 88.72 |
| linux | 3 | warm | 3 / 17 / 0 | — | — | 0.2 | 21.42 | 25.62 | 35.47 |
| linux | 3 | reconnect | 3 / 17 / 0 | 24.08 | 5.67 | 29.83 | 4.84 | 19.99 | 43.59 |
| linux | 4 | cold | 3 / 17 / 0 | 46.94 | 9.83 | 57.24 | 7.23 | 57.07 | 89.39 |
| linux | 4 | warm | 3 / 17 / 0 | — | — | 0.23 | 30.4 | 34.8 | 46.04 |
| linux | 4 | reconnect | 3 / 17 / 0 | 100.83 | 5.87 | 106.79 | 5.8 | 97.12 | 121.99 |
| linux | 5 | cold | 3 / 17 / 0 | 44.23 | 7.27 | 51.68 | 4.29 | 60.44 | 88.08 |
| linux | 5 | warm | 3 / 17 / 0 | — | — | 0.08 | 22.77 | 24.92 | 34.38 |
| linux | 5 | reconnect | 3 / 17 / 0 | 32.62 | 8.37 | 41.08 | 4.7 | 28.85 | 57.2 |

Windows cold rounds 2 and 4 lost one and five responses to deadlines. Logs showed four command-phase and two establishment-phase expirations across those bursts, with 216–250 ms spent in checkout. Warm rounds following those failures opened replacement connections. Linux passed all fifteen bursts. Both paths reused pooled connections and closed each application lifespan. Failures occurred outside the full suite, so suite contention is unnecessary to reproduce them. OS scheduling, the event-loop implementation, host load and port forwarding varied together. This comparison supports Linux verification and does not identify a single underlying cause. T26 still requires realistic deployment load, connection budgets and reconnect testing.

The baseline limiter passed the dedicated Linux outage/recovery check, all ten consecutive shared-quota regression rounds, and three consecutive full suites (179/179 in 125.81, 115.56 and 88.51 seconds). These suites ran inside the Linux client with disposable services sharing its network namespace on non-default loopback ports. The runtime keeps its original 250 ms deadlines.

## Same-origin browser integration

Use Next.js Route Handlers as the browser-facing API boundary. The browser sends requests to relative `/api` routes on the web origin. A server-only upstream URL points to FastAPI. FastAPI retains endpoint validation, JWT verification, ownership checks, and quotas. A same-origin browser flow needs no wildcard CORS. [Next.js backend-for-frontend guide](https://nextjs.org/docs/app/guides/backend-for-frontend)

| Frontend task | Integration requirements |
| --- | --- |
| T19 | Add an explicit route and method allowlist. Build upstream URLs from a fixed server-only base, route templates, and validated parameters. Set an upstream deadline, disable shared caching for authentication, account data, writes, and live enrichment, and avoid automatic retries for writes or authentication. Preserve API error JSON, status, `Retry-After`, `WWW-Authenticate`, and applicable `Cache-Control`. Keep `204` responses empty. The proxy and upstream must avoid logging tokens, credentials, or request bodies. |
| T20–T21 | Send nearby, search, details, and review requests through the same origin. Handle empty pages, `429` wait times, and `503` separately. Use the local catalogue for discovery. Treat comments as text and show data-origin labels and required attribution. |
| T22 | Forward login credentials to `POST /auth/login` over TLS. At the proxy, consume the JWT response and set host-only `HttpOnly`, `Secure`, `SameSite=Lax` cookies for the access and refresh credentials. Return a session result to the browser without JWTs. For upstream routes that require authentication, construct `Authorization: Bearer …` from the access cookie. The proxy refresh route reads the refresh cookie and sends it as JSON to `POST /auth/refresh`, then replaces the access cookie. Keep refresh cookies narrowly scoped where practical, clear credentials on logout, and prevent simultaneous refresh loops. Cookie clearing alone does not revoke the upstream refresh token. Verify login, refresh, an authenticated call, and `429` with `Retry-After` through the browser-facing proxy. |

Cookie-backed browser writes need CSRF protection. Require an exact configured web origin for unsafe methods, including login, refresh, and logout, reject a missing or mismatched origin, and use a session-bound CSRF token for authenticated mutations. Do not allow state changes on GET. Treat SameSite as an additional control. [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)

The [web foundation](../apps/web/README.md#same-origin-api) implements the health and profile reads and the shared origin, cookie, and CSRF policy. The browser-facing allowlist restricts mutations to explicit same-origin account handlers. Configure deployment-specific client address forwarding before verifying per-client quota isolation at T26.

Forward allowlisted data only. Do not pass browser cookies, raw authorization headers, `Host`, hop-by-hop headers, or client-supplied forwarding headers to FastAPI. Obtain client identity from the hosting provider's verified edge metadata and overwrite forwarding headers on the upstream hop. Restrict direct FastAPI access and configure Uvicorn to trust only the actual forwarding hops. Without a verified client-address path, requests can share the proxy's quota. T26 must verify isolation and spoof resistance through the actual deployed topology. [Uvicorn proxy configuration](https://uvicorn.dev/settings/)

### Catalogue and owned-review web integration

The public search handler validates named filters and projects independent catalogue data through the café decoder. Search URLs carry only the query and page. The private review lookup uses the validated token subject and the indexed user/café pair. It shares the session admission policy. A missing match returns 404 and the response omits reviewer identity. Replacement and deletion retain the separate user write quota and owner predicates. The web session boundary refreshes before writes and does not replay a mutation. After a confirmed write the client rereads both ownership and the public aggregate.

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

The [T26 deployment runbook](production-readiness.md) records local evidence, provider assumptions and open release gates.
