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

The table records work for the separate Final Backend Audit.
