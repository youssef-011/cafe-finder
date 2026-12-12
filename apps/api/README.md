# API

The FastAPI backend runs on Python 3.12. Install Docker with Compose and [uv](https://docs.astral.sh/uv/). From the repository root, copy `.env.example` to the ignored `.env` and set the database password and rate-limit secret. Set a separate JWT signing key to enable login and protected operations. Start PostgreSQL/PostGIS and Redis with `docker compose up -d --wait`. The [local services guide](../../README.md#local-services) includes service checks and shutdown commands.

From `apps/api`, install the locked dependencies, migrate the database, and start the API.

```sh
uv sync --locked --dev
uv run --locked alembic upgrade head
uv run --locked uvicorn app.main:create_app --factory --reload --no-proxy-headers --no-access-log
```

The local server provides [Swagger UI](http://127.0.0.1:8000/docs), [ReDoc](http://127.0.0.1:8000/redoc), and the [OpenAPI 3.1 document](http://127.0.0.1:8000/openapi.json). `GET /health` returns `200` and `{"status":"ok"}` without contacting external services. [Backend architecture](../../docs/architecture.md)

## Endpoint reference

| Method and path | Input or access | Success |
| --- | --- | --- |
| `GET /health` | Public | `200` liveness |
| `POST /users/register` | Email and password JSON | `201` account profile |
| `POST /auth/login` | Email and password JSON | `200` access and refresh tokens |
| `POST /auth/refresh` | Refresh token in JSON | `200` replacement access and refresh tokens |
| `POST /auth/logout` | Refresh token in JSON | `204` refresh family revoked |
| `GET /ready` | Public | `200` ready or `503` unavailable |
| `GET /me` | Bearer access token | `200` account profile |
| `GET /cafes/nearby` | Public. `lat`, `lng`, `radius`, and optional page parameters | `200` nearby cafes and distances |
| `GET /cafes/search` | Public. `q` or `tag`, plus optional filters, sort, and page parameters | `200` catalogue matches |
| `GET /cafes/{id}` | Public. Optional `include_google=true` | `200` cafe and enrichment status |
| `GET /favorites` | Bearer access token | `200` caller's favorites |
| `PUT /favorites/{cafe_id}` | Bearer access token | `204` saved |
| `DELETE /favorites/{cafe_id}` | Bearer access token | `204` unsaved |
| `GET /cafes/{cafe_id}/reviews` | Public | `200` review page and app-rating aggregate |
| `POST /cafes/{cafe_id}/reviews` | Bearer access token and review JSON | `201` created review |
| `GET /cafes/{cafe_id}/reviews/mine` | Access token | `200` caller’s review or `404` if absent. Both responses use `Cache-Control: private, no-store` |
| `GET /cafes/{cafe_id}/reviews/{review_id}` | Public | `200` review |
| `PUT /cafes/{cafe_id}/reviews/{review_id}` | Owner's access token and review JSON | `200` updated review |
| `DELETE /cafes/{cafe_id}/reviews/{review_id}` | Owner's access token | `204` deleted |

A `204` response has an empty body. Error responses use `{"detail":"message"}`. Handle `401` for invalid credentials or tokens, `404` for missing resources or failed review ownership checks, `409` for duplicate email or review, `422` for invalid input, `429` for exhausted quota, and `503` for unavailable services including request protection. `401` includes the Bearer challenge and `429` includes `Retry-After` in seconds. An unsupported method returns `405` with `Allow`. Unexpected failures return a generic `500`. Use the generated schema for each operation's response codes and examples.

## User registration

Run the database migrations before calling `POST /users/register`. The endpoint accepts an email and a 15–128 character password. Emails are normalized and compared case-insensitively. A successful request returns HTTP 201 with the user ID, email, and creation time. Invalid input returns 422, an already registered email returns 409, and an unavailable registration service returns 503.

```json
{"email":"visitor@example.com","password":"example-passphrase-only"}
```

```json
{"id":"d82d684e-4761-4edc-a9da-2f7b6dd82b34","email":"visitor@example.com","created_at":"2026-12-10T10:00:00Z"}
```

Each worker owns a lazily initialized SQLAlchemy engine and a shared session factory. The registration service owns the transaction and commits before a 201 is returned. Password hashing happens before a session is opened. Registration and login share four Argon2id work slots per worker and return 503 if all slots are occupied.

## Authentication

To enable authentication, set `CAFE_FINDER_JWT_SECRET` in the repository root `.env` or the process environment. Generate a unique 32-byte random key encoded as 64 hex characters, for example with Python's `secrets.token_hex(32)`. Process variables take precedence. An unset key leaves authentication unavailable while the API can still serve registration and liveness.

| Endpoint | Request | Successful response |
| --- | --- | --- |
| `POST /auth/login` | JSON `email` and `password` | `access_token`, `refresh_token`, `token_type` |
| `POST /auth/refresh` | JSON `refresh_token` | Replacement `access_token`, `refresh_token` and `token_type` |
| `POST /auth/logout` | JSON `refresh_token` | `204` family revoked |
| `GET /me` | `Authorization: Bearer <access_token>` | `id`, `email`, `created_at` |

Token responses use `Cache-Control: no-store`. Credentials and tokens belong in the request body or authorization header. Invalid credentials return the same 401 response for an unknown email and an incorrect password. `/me` and refresh also return 401 for an invalid token or a user that no longer exists.

Access tokens default to 900 seconds and refresh tokens to 604800 seconds. Override them with `CAFE_FINDER_JWT_ACCESS_TTL_SECONDS` (60–3600) and `CAFE_FINDER_JWT_REFRESH_TTL_SECONDS` (3601–2592000). Access and refresh tokens have distinct audiences and token types. Each successful refresh consumes its token. Replaying a consumed token revokes the family, including its latest refresh token. The original refresh deadline remains fixed. Protect both tokens in transit and storage, and use a distinct key per deployment.

## Environment settings

Database, JWT, Places, rate-limit, and seed settings load from the repository root `.env`. The API and demo seed resolve app name and environment from the repository root, with an optional override in `apps/api/.env`. Process variables take precedence regardless of launch directory. To use another settings file, pass it explicitly with `uv run --env-file`. Values such as Redis URLs with credentials and signing keys belong in an ignored settings file or a secret manager.

| Variable | Default or requirement |
| --- | --- |
| `CAFE_FINDER_APP_NAME` | `Cafe Finder API` |
| `CAFE_FINDER_ENVIRONMENT` | `development`. Also accepts `test` and `production`. |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `127.0.0.1`, `5432` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database and user default to `cafe_finder`. A nonempty password is required for database operations and Compose. |
| `REDIS_PORT` | Compose publishes Redis on loopback port `6379`. Update the configured Redis URLs if this changes. |
| `CAFE_FINDER_JWT_SECRET` | Required for token issuance and protected operations. Use 64 random hexadecimal characters. |
| `CAFE_FINDER_JWT_ACCESS_TTL_SECONDS`, `CAFE_FINDER_JWT_REFRESH_TTL_SECONDS` | `900` and `604800`, respectively |
| `CAFE_FINDER_RATE_REDIS_URL`, `CAFE_FINDER_RATE_KEY_SECRET` | Both required for limited routes. The Compose example uses `redis://127.0.0.1:6379/1` and requires a separate 64-character hexadecimal secret. |
| `CAFE_FINDER_RATE_NAMESPACE`, `CAFE_FINDER_RATE_WINDOW_SECONDS` | `default` and `60`, respectively |
| `CAFE_FINDER_RATE_ADMISSION_DEADLINE_MS` | Integer from 250 to 500 ms. Default 250. The loopback portfolio launcher sets 500. One deadline covers pool checkout, connection setup and the atomic quota command. |
| `CAFE_FINDER_RATE_REGISTRATION_LIMIT`, `CAFE_FINDER_RATE_LOGIN_LIMIT`, `CAFE_FINDER_RATE_REFRESH_LIMIT`, `CAFE_FINDER_RATE_SESSION_LIMIT` | `5`, `10`, `30`, and `120` per window, respectively |
| `CAFE_FINDER_RATE_CATALOGUE_LIMIT`, `CAFE_FINDER_RATE_WRITE_LIMIT`, `CAFE_FINDER_RATE_GOOGLE_LIMIT` | `60`, `30`, and `10` per window, respectively |
| `CAFE_FINDER_RATE_GOOGLE_GLOBAL_LIMIT`, `CAFE_FINDER_RATE_GOOGLE_GLOBAL_WINDOW_SECONDS` | `300` attempts per `3600` seconds for the deployment |
| `CAFE_FINDER_PLACES_API_KEY`, `CAFE_FINDER_PLACES_REDIS_URL` | Optional. The key enables live Google lookups and the Redis URL enables ID caching only. |
| `CAFE_FINDER_PLACES_TIMEOUT_SECONDS`, `CAFE_FINDER_PLACES_MAX_ATTEMPTS`, `CAFE_FINDER_PLACES_ID_CACHE_TTL_SECONDS` | `3` seconds, `3` attempts, and `86400` seconds, respectively |
| `CAFE_FINDER_DEMO_PASSWORD` | Required only when creating missing demo accounts. Use a unique 15–128 character password. |

## Database migrations

Start the database using the [local services instructions](../../README.md#local-services). Alembic and SQLAlchemy use the same `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_PORT` settings from the repository root `.env`. The database host defaults to `127.0.0.1`. Set `POSTGRES_HOST` to use another host. Process environment variables take precedence for all database settings.

Run these commands from `apps/api` after `uv sync --locked`.

```sh
uv run --locked alembic upgrade head
uv run --locked alembic current
uv run --locked alembic check
```

The API and migrations use the `public` schema. The initial revision, `0001_enable_postgis`, enables PostGIS if needed. On a fresh database, the PostgreSQL server needs the PostGIS extension files and the migration role needs permission to enable it. A downgrade to `base` removes the Alembic revision marker and preserves the shared extension.

Revision `0002_create_users` adds the users table. Downgrading that revision drops the users table and its data. Use `Base` for new ORM models and import their modules in the Alembic environment so autogeneration sees their tables. Autogeneration reflects only modeled tables, keeping PostGIS objects outside its scope. Write table-drop migrations explicitly. The API liveness endpoint can still run without database settings or a database connection.

## Cairo demonstration seed

The seed adds **34 cafes**, two demo accounts, six favorite links, and six fictional reviews. It covers Zamalek, Downtown, Maadi, Heliopolis, and Nasr City in Cairo.

- **24 mapped cafes** come from the [OpenStreetMap snapshot](app/seed_data/cairo_osm.json) dated December 9, 2026 UTC. The file records the Overpass query and original node IDs. Names, locations, available street fields, and selected mapped amenities come from OpenStreetMap. A district and city label is used where street data is absent. The source is a community snapshot and business status, addresses, and amenities can change. Ratings and prices are left unset for these records. The subset is licensed under ODbL 1.0. Preserve visible **© OpenStreetMap contributors** attribution with a link to the copyright page when publicly displaying this data, and keep the licensed snapshot available. [OpenStreetMap copyright](https://www.openstreetmap.org/copyright) · [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)
- **10 fictional cafes** in the [demo fixture](app/seed_data/cairo_demo.json) use a `Demo ·` name prefix and a `synthetic-demo` tag. Their addresses, ratings, prices, and amenities are original demonstration fixtures. The six seeded comments are labeled `Fictional demo review` and belong only to fictional cafes. The two accounts use reserved example.com addresses. All seeded Google place IDs are null. The seed connects only to the local PostgreSQL server and makes no provider requests.

### Initialize a separate demo environment

From the repository root, copy `.env.example` to the ignored `.env.demo` file. Set `POSTGRES_DB=cafe_finder_demo`, `POSTGRES_USER=cafe_finder_demo`, `POSTGRES_HOST=127.0.0.1`, and `CAFE_FINDER_ENVIRONMENT=development`. Choose free loopback ports such as `POSTGRES_PORT=5547` and `REDIS_PORT=6381`. Set `CAFE_FINDER_RATE_REDIS_URL=redis://127.0.0.1:6381/1` to match the Redis port and use a dedicated rate namespace such as `demo`. Supply a local PostgreSQL password, fresh JWT and rate-limit secrets, and a unique 15–128 character `CAFE_FINDER_DEMO_PASSWORD` that you do not reuse elsewhere. Process variables can override this file. Clear conflicting settings before running the commands.

```sh
docker compose --env-file .env.demo -p cafe-finder-demo up -d --wait
cd apps/api
uv run --locked --env-file ../../.env.demo alembic upgrade head
uv run --locked --env-file ../../.env.demo python -m app.seed --confirm cafe_finder_demo
uv run --locked --env-file ../../.env.demo uvicorn app.main:create_app --factory --port 8001 --no-proxy-headers --no-access-log
```

The Compose project creates its own database volume. Use a new, separate Compose project name and free ports to initialize another clean copy, keeping the required demo database and role names. The command refuses production, non-loopback targets, and other database or login role names. It checks the connected database and role before writing. A single transaction and a PostgreSQL advisory lock protect against partial writes and concurrent seed runs. Stable IDs make reruns insert only missing fixtures. Existing rows, account passwords, and edits are preserved. A conflicting demo account aborts the run. A rerun restores missing fixture links but never wipes data.

Try nearby discovery around latitude `30.0636`, longitude `31.2199` with a 3,000 m radius. Search with `q=demo&tag=wifi&min_rating=4.5&price_level=2` to get two results. `tag=openstreetmap` finds the mapped cafes and `tag=no-such-demo-tag` shows the empty state. Use a small `limit` to exercise pagination. Open **Demo · Lantern Reading Room** to see two fictional reviews and an app average of 4.5, separate from its fictional catalogue rating. Sign in as `nour.demo@example.com` or `sami.demo@example.com` with the password set at seeding to browse their favorites.

## Cafe catalogue

Revision `0003_create_cafes` adds the `cafes` table. A cafe has a UUID, nonblank name and address, a required location, and a tag array that defaults to empty. Ratings (`0–5`), price levels (`0–4`), and the Google place ID are optional. Place IDs are stored as case-sensitive text, and each non-null ID can link to one cafe. Use the raw Google `id` value when linking a cafe.

`CafeCreate` and `CafeResponse` expose named `latitude` and `longitude` fields in degrees. Latitude ranges from −90 to 90 and longitude from −180 to 180. The repository writes PostGIS points in `POINT(longitude latitude)` order, so X is longitude and Y is latitude. It flushes into the caller's transaction. The `geography(POINT, 4326)` column and GiST index support meter-based radius filtering with `ST_DWithin` and distance measurement with `ST_Distance`, including across different latitudes. Cast to geometry only when extracting coordinate components. [PostGIS distance and index guidance](https://postgis.net/docs/ST_DWithin.html)

The durable catalogue is for data collected independently or licensed for permanent storage. `google_place_id` is the link to Google Places and can be retained under the place ID exemption. Google-sourced names, addresses, ratings, pricing, categories, coordinates, and payloads stay out of this table. The public API supports live details only for existing catalogue records with a place ID. Evaluate any temporary cache against the terms that apply to the Google billing account and the specific fields before implementing it. [Google Places storage policy](https://developers.google.com/maps/documentation/places/web-service/policies)

Downgrading `0003_create_cafes` drops the cafe table and its data. The integration suite exercises the upgrade from `0002_create_users`, downgrade, and re-upgrade in a disposable database.

## Nearby cafes

`GET /cafes/nearby` is a public, read-only search of the independent catalogue. Run the migrations before querying it.

| Parameter | Accepted values |
| --- | --- |
| `lat` | Required latitude in degrees from −90 to 90 |
| `lng` | Required longitude in degrees from −180 to 180 |
| `radius` | Required inclusive radius from 1 to 50,000 meters |
| `limit` | 1–100 cafes per page, default 20 |
| `offset` | 0–10,000, default 0 |

```http
GET /cafes/nearby?lat=30.0444&lng=31.2357&radius=1500&limit=2
```

```json
{
  "items": [
    {
      "id": "7bb7ef61-d47b-4e8e-b507-3de354847cbc",
      "name": "Example Cafe",
      "address": "Example address, Cairo",
      "latitude": 30.0444,
      "longitude": 31.2357,
      "rating": null,
      "price_level": null,
      "tags": [],
      "google_place_id": null,
      "distance_m": 0.0
    }
  ],
  "limit": 2,
  "offset": 0,
  "next_offset": null
}
```

The repository binds coordinates, radius, and pagination through SQLAlchemy. It constructs the SRID 4326 search point with longitude first. `ST_DWithin` filters the geography column using the GiST index when the planner chooses it. Spheroidal `ST_Distance` then sorts matches in meters, with UUID as the tie-breaker. The index filter adds one micrometer to compensate for rounding differences between the PostGIS functions. The repository enforces the requested radius against the returned distance, so the boundary remains inclusive. A single query reads up to `limit + 1` rows to find the next offset. Coordinates in the response are named `latitude` and `longitude`. [PostGIS radius filtering](https://postgis.net/docs/ST_DWithin.html) · [PostGIS distance calculation](https://postgis.net/docs/ST_Distance.html)

An empty result is `200` with `items: []`. `next_offset` is `null` at the end of results or when the next offset would exceed the limit. Offset pages can shift if the catalogue changes between requests. Large or dense search areas can still require calculating and sorting distances for many matches. The query runs in a worker thread and returns only local cafe fields. Linked Google place IDs are returned as identifiers, and the search makes no provider requests.

Invalid parameters return `422`, and database or request-protection failures return a sanitized `503`. Catalogue and public review reads share a Redis quota of 60 requests per minute per client address by default. Workers share counters, and a worker restart preserves the counters in Redis. Clients sharing an address share the quota. Exhaustion returns `429` with `Retry-After`.

## Cafe details and search

`GET /cafes/{id}` looks up a local cafe by UUID. An invalid UUID returns `422` and an unknown UUID returns `404`. Details include the catalogue record in `cafe`. Set `include_google=true` to request live Google details for a linked ID. Omitted opt-in, missing links, missing configuration, and upstream errors produce `google: null` with `google_status` set to `not_requested`, `not_linked`, `not_configured`, or `unavailable`. The local record remains available in all four cases.

```http
GET /cafes/7bb7ef61-d47b-4e8e-b507-3de354847cbc
```

```json
{
  "cafe": {
    "id": "7bb7ef61-d47b-4e8e-b507-3de354847cbc",
    "name": "Example Cafe",
    "address": "Example address, Cairo",
    "latitude": 30.0444,
    "longitude": 31.2357,
    "rating": 4.5,
    "price_level": 2,
    "tags": ["wifi"],
    "google_place_id": null
  },
  "google_status": "not_requested",
  "google": null
}
```

On successful enrichment, `google_status` is `available` and `google` carries the live Place Details response, including its third-party attribution. Opt-in responses use `Cache-Control: no-store`. Live content stays outside the catalogue and provider display must follow Google’s attribution and applicable map-use rules. Explicit lookups can incur Place Details charges. [Google Places policy](https://developers.google.com/maps/documentation/places/web-service/policies)

`GET /cafes/search` searches the independent catalogue. Supply a name prefix, a tag, or both. Multiple conditions are combined with AND.

| Parameter | Behavior |
| --- | --- |
| `q` | Case-insensitive literal name prefix, 2–100 characters |
| `tag` | Case-insensitive exact tag, 1–64 characters |
| `min_rating` | Optional minimum rating from 0 to 5 |
| `price_level` | Optional exact price level from 0 to 4 |
| `sort` | `name` by default, or `rating` for highest rated first with unrated cafes last |
| `limit`, `offset` | Same bounds and defaults as nearby search |

```http
GET /cafes/search?q=Example&tag=wifi&min_rating=4&price_level=2&sort=rating&limit=10
```

```json
{"items": [], "limit": 10, "offset": 0, "next_offset": null}
```

Search binds parameters and treats `%`, `_`, and the escape character literally. Migration `0004_index_cafe_search` adds a B-tree pattern index on the lowercased name and a GIN expression index on lowercased tags. Sorting uses case-insensitive name and UUID as tie-breakers. As with nearby search, one query fetches one extra row for pagination. Prefix and tag matching follow PostgreSQL case conversion and do not add accent folding, transliteration, or fuzzy matching. Offset pages may shift when the catalogue changes.

Nearby and search can discover only cafes already in the independent catalogue. Live Google details can supplement a linked record when requested. They do not populate the catalogue or add search results.

## Favorites

Send a valid access token in `Authorization: Bearer <access-token>` for all three operations. The API takes the user ID from the validated token and scopes every favorite query to that user. Requests with missing, invalid, expired, or refresh tokens receive `401` with a Bearer challenge.

| Request | Result |
| --- | --- |
| `PUT /favorites/{cafe_id}` | `204 No Content` when the cafe is saved, including repeat requests. A repeat preserves the original save timestamp. |
| `DELETE /favorites/{cafe_id}` | `204 No Content` when the cafe exists, including when it was already unsaved. |
| `GET /favorites?limit=20&offset=0` | `200 OK` with local cafe records and their save times. |

Both mutations return `404` for a missing catalogue cafe and `422` for an invalid cafe UUID. List requests accept a limit of 1–100 and an offset of 0–10,000. Favorites are ordered by save time descending, then cafe UUID descending. Use `next_offset` to request the next page when present. Offset pages can shift as favorites are added or removed.

```http
PUT /favorites/123e4567-e89b-42d3-a456-426614174000
Authorization: Bearer <access-token>

GET /favorites?limit=1&offset=0
Authorization: Bearer <access-token>

DELETE /favorites/123e4567-e89b-42d3-a456-426614174000
Authorization: Bearer <access-token>
```

Both mutations return an empty body. An example list response follows.

```json
{
  "items": [
    {
      "cafe": {
        "id": "123e4567-e89b-42d3-a456-426614174000",
        "name": "Example Cafe",
        "address": "Example Street, Cairo",
        "latitude": 30.05,
        "longitude": 31.24,
        "rating": null,
        "price_level": null,
        "tags": ["wifi"],
        "google_place_id": null
      },
      "favorited_at": "2026-12-10T12:00:00Z"
    }
  ],
  "limit": 1,
  "offset": 0,
  "next_offset": null
}
```

Migration `0005_create_favorites` adds the composite primary key `(user_id, cafe_id)` and two foreign keys with `ON DELETE CASCADE`. Deleting a user or a cafe removes its favorite links. An index on `(user_id, created_at, cafe_id)` supports listing, and a separate cafe index supports cafe-side cascades. Downgrading this migration deletes the favorite links.

The synchronous handlers run in FastAPI's worker pool. The favorites service owns one short-lived transaction per operation and rolls it back on failure. PostgreSQL resolves concurrent adds with `ON CONFLICT DO NOTHING`. Removal always targets the authenticated user's row. Listing joins favorites and cafes in one query and does not call Google Places. Successful responses send `Cache-Control: no-store`.

## Reviews and ratings

| Request | Authentication | Result |
| --- | --- | --- |
| `POST /cafes/{cafe_id}/reviews` | Access token | `201 Created` with the new review, or `409` if the caller already reviewed this cafe |
| `GET /cafes/{cafe_id}/reviews?limit=20&offset=0` | Public | `200 OK` with a page of reviews and the cafe's app-review aggregate |
| `GET /cafes/{cafe_id}/reviews/mine` | Access token | `200` caller’s review or `404` if absent. Both responses use `Cache-Control: private, no-store` |
| `GET /cafes/{cafe_id}/reviews/{review_id}` | Public | `200 OK` with the specified review |
| `PUT /cafes/{cafe_id}/reviews/{review_id}` | Review owner's access token | `200 OK` with the replacement rating and comment |
| `DELETE /cafes/{cafe_id}/reviews/{review_id}` | Review owner's access token | `204 No Content` with an empty body |

Send `Authorization: Bearer <access-token>` for writes. The validated token determines the owner. A missing review, a review on a different cafe, and an attempted write by another user all return `404`. Creation and listing return `404` for a missing cafe. Invalid authentication returns `401`, and invalid inputs return `422`. Public reads share the distributed catalogue limit.

POST and PUT require an integer `rating` from 1 through 5. The optional `comment` must have 1–2,000 characters after trimming and may contain line breaks and tabs. A missing or null comment on PUT clears the existing comment. Treat comments as untrusted text and render them through text nodes or escaped templates. Responses contain review and cafe IDs plus timestamps. Reviewer account details are private.

```http
POST /cafes/123e4567-e89b-42d3-a456-426614174000/reviews
Authorization: Bearer <access-token>
Content-Type: application/json

{"rating": 5, "comment": "Quiet in the afternoon."}
```

```json
{
  "id": "2b36e6d1-1b86-46cf-a18f-4735f6e5fe01",
  "cafe_id": "123e4567-e89b-42d3-a456-426614174000",
  "rating": 5,
  "comment": "Quiet in the afternoon.",
  "created_at": "2026-12-10T12:00:00Z",
  "updated_at": "2026-12-10T12:00:00Z"
}
```

```http
GET /cafes/123e4567-e89b-42d3-a456-426614174000/reviews?limit=1&offset=5
```

```json
{"items": [], "review_rating": {"count": 1, "average": 5.0}, "limit": 1, "offset": 5, "next_offset": null}
```

The list orders reviews by creation time descending, then review UUID descending. The limit is 1–100 and the offset is 0–10,000. Pages can shift when reviews are added or removed. PostgreSQL computes the count and arithmetic mean of all app reviews for the cafe in the same statement snapshot as the page. A cafe with zero reviews returns count `0` and average `null`. This aggregate leaves the independent catalogue rating and any live Google data untouched. Review requests make no Google calls. Computing averages on demand scans the cafe's review ratings on each list request.

Migration `0006_create_reviews` adds a UUID primary key, a unique user-cafe pair, rating and comment checks, an index for cafe-scoped listing, and cascading foreign keys to users and cafes. Downgrading drops the review data. The service owns the transaction, with rollback and session cleanup on failure. The unique constraint resolves concurrent creates, and SQL update and delete statements check ownership as part of the write.

## Google Places and Redis

The backend exposes a reusable Places API (New) client through the application lifespan. Internal ID resolution requests only `id`. Live Place Details requests `id`, `displayName`, `formattedAddress`, `location`, and `attributions`. The `displayName` field triggers Place Details Pro pricing. Ratings, reviews, and opening hours are outside this field mask. Preserve the Google Maps attribution and returned third-party attribution when displaying live content. Before showing live data on a map or alongside another provider, check the terms for the billing region and the specific use. [Places API field masks and SKUs](https://developers.google.com/maps/documentation/places/web-service/place-details) · [Attribution policy](https://developers.google.com/maps/documentation/places/web-service/policies) · [EEA terms](https://cloud.google.com/terms/maps-platform/eea/maps-service-terms)

**Storage.** Google place IDs may be retained indefinitely under the place ID exemption. The standard and EEA Places terms allow temporary latitude and longitude caching for up to 30 consecutive calendar days, with deletion afterward. Redis stores only ID-resolution responses, using a versioned namespace and a 24-hour TTL that is not renewed on reads. Live details, including coordinates and attribution, stay out of Redis and the independent `cafes` catalogue. A cache miss or Redis outage triggers a live ID lookup. A TTL alone does not make other Google content eligible for storage. [Place ID exemption](https://developers.google.com/maps/documentation/places/web-service/place-id) · [Standard terms](https://cloud.google.com/maps-platform/terms/maps-service-terms) · [EEA terms](https://cloud.google.com/terms/maps-platform/eea/maps-service-terms)

**Manual setup.** In a Google Cloud project with billing configured, enable **Places API (New)**. Create a backend key restricted to that API and to the backend's public egress IP addresses. Put it in `CAFE_FINDER_PLACES_API_KEY` in the ignored root `.env` or inject it through the server's secret manager. The client sends it in the `X-Goog-Api-Key` header. Configure `CAFE_FINDER_PLACES_REDIS_URL` to enable caching. The Compose Redis URL is `redis://127.0.0.1:6379/0` with the default port. Use `rediss://` for a remote TLS-enabled Redis service. An unset API key leaves the Places client disabled. [Google Cloud key setup](https://developers.google.com/maps/documentation/places/web-service/get-api-key) · [API key security](https://developers.google.com/maps/api-security-best-practices)

Optional environment settings are `CAFE_FINDER_PLACES_TIMEOUT_SECONDS` (default 3, range 0.1–10), `CAFE_FINDER_PLACES_MAX_ATTEMPTS` (default 3, range 1–3), and `CAFE_FINDER_PLACES_ID_CACHE_TTL_SECONDS` (default 86400, range 1–2592000). Each Google attempt has a wall-clock deadline. Network failures, timeouts, and selected transient HTTP statuses retry with exponential backoff. Quota, authentication, validation, redirect, and malformed-response failures return immediately as sanitized errors. Redis commands have a short deadline, and the HTTP client and Redis pool close on application shutdown.

## API protection

Copy the rate-limit settings from the root `.env.example`. Set `CAFE_FINDER_RATE_KEY_SECRET` in the ignored root `.env` or a secret manager. Generate 64 random hex characters with `uv run --locked python -c "import secrets; print(secrets.token_hex(32))"`. Use a secret independent of JWT signing and share the same secret, namespace, settings, and rate Redis primary across every worker and replica serving the deployment. Use a distinct namespace per deployment and restrict Redis network and ACL access. The Compose URL uses logical database 1 and the optional Places ID cache uses database 0. For remote Redis, use `rediss://` with verified TLS and configure a non-evicting rate-limit store.

| Policy | Default | Identity |
| --- | --- | --- |
| Registration | 5 per minute | Client |
| Login | 10 per minute | Client |
| Refresh | 30 per minute | Client |
| Bearer-authenticated routes, including `/me`, favorites listing and the private review lookup | 120 per minute | Client, before verifying the token |
| Catalogue and public review reads | 60 per minute combined | Client |
| Favorites and review writes | 30 per minute combined | Validated user, in addition to the client bearer limit |
| Live Google enrichment | 10 upstream attempts per minute | Client, in addition to the catalogue quota |
| Live Google enrichment deployment cap | 300 upstream attempts per hour | All clients and workers |

`CAFE_FINDER_RATE_WINDOW_SECONDS` sets the common client and user window. Each policy's `*_LIMIT` can be configured independently. `CAFE_FINDER_RATE_GOOGLE_GLOBAL_WINDOW_SECONDS` sets the separate deployment cap window. Each fixed window starts on the first admitted operation. Redis runs one Lua check per decision and sets the expiry atomically. Refused requests consume no further capacity in the checked buckets. Google checks its client and deployment quotas together before each outbound attempt, including retries. Local-only details, missing links, and missing Google configuration make no outbound attempts and use only the catalogue quota. [Redis fixed-window counters](https://redis.io/docs/latest/commands/incr/)

All rate-limit denials return `429` with the remaining wait rounded up in the `Retry-After` header. When multiple counters are exhausted, the header gives the longest wait. The body is `{"detail":"Rate limit exceeded."}`. Missing limiter configuration, Redis connection errors, and Redis timeouts fail closed on every limited route with `503` and `{"detail":"Request protection is unavailable."}`. Authentication, database operations guarded by the failed check, and Google attempts do not proceed. `/health` remains a liveness endpoint independent of Redis and PostgreSQL. API schema and documentation routes are also independent. The pool reconnects on later requests. A Redis timeout may still have consumed a counter increment. The local Argon2id concurrency guard remains separate.

The app uses the ASGI connection's client address and never parses forwarding headers itself. IPv4-mapped addresses use the IPv4 bucket, IPv6 clients share a bucket within their /64, and missing or invalid addresses share one fallback bucket. The direct-run command disables forwarding. Behind a proxy, restrict backend access to the proxy, configure it to strip client-supplied forwarding headers and set the verified client address, and run Uvicorn with `--proxy-headers --forwarded-allow-ips` set to explicit trusted proxy addresses or networks. Never use a wildcard trust list. [Uvicorn proxy settings](https://uvicorn.dev/settings/)

Redis keys contain the deployment namespace, policy, and an HMAC of the relevant client address or user ID. They contain no raw addresses, user IDs, credentials, emails, or tokens. The structured request event records method, route template, status, and duration. It omits raw paths, queries, identities, headers, and bodies. Keep Uvicorn's raw access log disabled using `--no-access-log` and apply equivalent redaction at the proxy.

### Backend audit follow-up

The `rate_limit.redis_failure` event records the quota policy, failure class, phase, and elapsed milliseconds. Checkout time includes the connection-establishment and readiness check time. The command phase covers Redis execution and response handling after checkout. These events omit exception messages, URLs, keys, and client or account identifiers. See the [mandatory T26 gates](../../docs/architecture.md#mandatory-t26-pre-deployment-gates).

Fixed windows allow bursts around expiry, and clients behind shared addresses share quotas. Registration, login, refresh and logout also share a deployment-wide budget, including requests from unrelated addresses. Use the deployment-wide Google cap alongside Google Cloud quotas and billing alerts. Redis restarts, failover to an out-of-date replica, eviction, or changes to the namespace or identity secret can reset coverage. The limiter targets a single logical Redis primary and does not support Redis Cluster routing. Redis outage monitoring matters because protected routes return `503` until checks recover. The API budgets operate after HTTP parsing begins, so apply request-size and connection limits at the edge.

## Verification

GitHub Actions runs tests, Ruff lint and formatting checks, and strict mypy on Python 3.12 for pushes to `main` and pull requests targeting `main`. CI installs from the lockfile and provides dedicated PostGIS and Redis services. Database fixtures create temporary databases and clean them up. The seed integration tests also create and clean up their own demo database and role inside the isolated test server. Registration uses Redis for request protection.

```sh
uv sync --locked --dev
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv lock --check
```

From the repository root, run `actionlint .github/workflows/api-ci.yml` to validate the workflow. For checks that need neither test service, run `uv run --locked pytest -m "not integration"` from `apps/api`. The OpenAPI contract tests run in that group and verify the documentation URLs, paths, security declarations, response models, and examples.

### Isolated integration tests

For backend release verification from Docker Desktop on Windows, use a Linux Python client and disposable Linux services. The [environment comparison](../../docs/architecture.md#t21-windows-and-linux-baseline-comparison) records both the passing internal-network measurements and the Windows published-port failures. The host workflow below remains useful for diagnosing that path.

The following POSIX shell example runs from `apps/api` with Docker and uv available. It uses the tested linux/amd64 Python image, an exported hash-locked dependency set and a private loopback network namespace shared by the three containers. Only application code, migrations, tests and tool configuration enter the client. The database and Redis listen on non-default test ports inside the namespace.

```sh
(
  set -eu
  tmp=$(mktemp -d)
  suffix=$(basename "$tmp")
  client="cafe-client-$suffix"
  pg="cafe-pg-$suffix"
  redis="cafe-redis-$suffix"
  cleanup() {
    docker rm -f "$redis" "$pg" "$client" >/dev/null 2>&1 || true
    rm -f "$tmp/requirements.txt"
    rmdir "$tmp"
  }
  trap cleanup EXIT
  export POSTGRES_PASSWORD=$(uv run --locked python -c 'import secrets; print(secrets.token_urlsafe(24))')
  export CAFE_FINDER_TEST_POSTGRES_PASSWORD="$POSTGRES_PASSWORD"
  uv export --locked --no-emit-project -o "$tmp/requirements.txt" --quiet
  docker run -d --name "$client" --platform linux/amd64 -w /repo/apps/api \
    -e CAFE_FINDER_TEST_POSTGRES_PASSWORD -e CAFE_FINDER_TEST_POSTGRES_PORT=5548 \
    -e CAFE_FINDER_TEST_REDIS_PORT=6382 \
    python@sha256:1aaa65a85fda306ffb8b910824d4e93bdce61e212c7e87168123ea3073b41a1a sleep infinity
  docker cp "$tmp/requirements.txt" "$client:/tmp/requirements.txt"
  docker exec "$client" python -m pip install --require-hashes --only-binary=:all: -r /tmp/requirements.txt
  for file in app tests migrations alembic.ini pyproject.toml; do
    docker cp "$file" "$client:/repo/apps/api/"
  done
  docker run -d --name "$pg" --network "container:$client" -e POSTGRES_PASSWORD \
    -e POSTGRES_USER=cafe_finder_test -e POSTGRES_DB=cafe_finder_test -e PGPORT=5548 \
    postgis/postgis@sha256:01a6a70e41e6c4467c8f55f6063555ed72db2d6662cd0d571040d42eadaeb6f6 \
    -p 5548 -c listen_addresses=127.0.0.1
  docker run -d --name "$redis" --network "container:$client" \
    redis@sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe \
    redis-server --bind 127.0.0.1 --port 6382
  for i in $(seq 1 90); do
    docker exec "$pg" pg_isready -h 127.0.0.1 -p 5548 -U cafe_finder_test && break
    sleep 1
  done
  docker exec "$pg" pg_isready -h 127.0.0.1 -p 5548 -U cafe_finder_test
  docker exec "$redis" redis-cli -p 6382 ping
  docker exec "$client" python -m pytest -q
)
```

Use disposable services on free loopback ports other than the regular PostgreSQL and Redis defaults. From `apps/api`, the following example uses a POSIX shell and Docker. The password is generated for this test container only.

```sh
export CAFE_FINDER_TEST_POSTGRES_PORT=5548
export CAFE_FINDER_TEST_REDIS_PORT=6382
export CAFE_FINDER_TEST_POSTGRES_PASSWORD="$(uv run --locked python -c 'import secrets; print(secrets.token_urlsafe(24))')"
POSTGRES_PASSWORD="$CAFE_FINDER_TEST_POSTGRES_PASSWORD" docker run --detach --rm \
  --name cafe-finder-test-pg -p "127.0.0.1:$CAFE_FINDER_TEST_POSTGRES_PORT:5432" \
  -e POSTGRES_USER=cafe_finder_test -e POSTGRES_DB=cafe_finder_test -e POSTGRES_PASSWORD \
  postgis/postgis:17-3.5
docker run --detach --rm --name cafe-finder-test-redis \
  -p "127.0.0.1:$CAFE_FINDER_TEST_REDIS_PORT:6379" redis:7.4-alpine
```

Wait for both service checks to succeed, then run the suite and stop the two test containers.

```sh
docker exec cafe-finder-test-pg pg_isready -h 127.0.0.1 -U cafe_finder_test -d cafe_finder_test
docker exec cafe-finder-test-redis redis-cli ping
uv run --locked pytest
docker stop cafe-finder-test-pg cafe-finder-test-redis
```

When the dedicated test variables are absent, the corresponding service-backed tests are skipped. The fixtures opt in to the isolated services and do not use the development database. All automated Google requests are mocked.

Production role grants, readiness, abuse limits, connection budgets, sign-out and recovery are documented in the [deployment runbook](../../docs/production-readiness.md).
