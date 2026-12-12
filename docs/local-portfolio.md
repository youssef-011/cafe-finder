# Local portfolio demonstration

The original T26 objective was “Deploy API (Render/Railway/Fly) + web (Vercel), env wiring”. The owner approved local delivery under a strict zero-cost hosting budget. Public cloud deployment is deferred. The [production gate matrix](t26-remediation.md), [image findings](t26-image-findings.csv) and [Redis measurements](t26-redis-rounds.csv) remain relevant to any future hosting decision.

Run this demo on a trusted personal computer with Docker Compose v2, Python 3 and Node 24. It requires no hosting subscription. The only published container port is the API on loopback. Keep the stack off public tunnels and shared networks while the image and reliability gates remain open.

From the repository root run `python deploy/local_portfolio.py`. The launcher creates independent random credentials in the ignored root `.env.portfolio`, builds the non-root API, bootstraps separate database identities, migrates, grants runtime privileges and seeds the dedicated demo database. The seed shares the database network namespace to preserve its loopback guard. PostgreSQL and Redis use persistent volumes. Preserve the settings file with its volumes, restrict its filesystem ACL to the local owner, and exclude it from shared archives. Repeat execution verifies runtime grants and readiness without resetting the database.

Start the web application from PowerShell:

```powershell
Set-Location apps/web
$env:CAFE_FINDER_API_ORIGIN = 'http://127.0.0.1:8322'
$env:CAFE_FINDER_WEB_ORIGIN = 'http://127.0.0.1:3000'
npm ci
npm run build
npm run start -- --hostname 127.0.0.1 --port 3000
```

Browse the exact web origin above. Initial downloads need network access. The map uses the approved public tile service; the catalogue and nearby list continue working locally when tiles are unavailable. Live Google enrichment remains disabled. Stop the web process and, from the repository root, run:

```sh
docker compose --env-file .env.portfolio -f deploy/compose.portfolio.yaml stop
```

For an offline walkthrough, show the landing page, search for the Demo prefix and wifi tag, and open a fictional café. Keep the fiction labels visible and distinguish the catalogue rating from the community average. The recorded local walkthrough and three screenshots are external development evidence. Use the existing gallery for real-tile and fallback examples. A recording can be shared without transmitting accounts, credentials or local databases.

## Troubleshooting

- If startup reports a port collision, stop the other local process using 8322 or 3000. Use the documented loopback addresses for both the build and runtime; changing between localhost and 127.0.0.1 can invalidate the exact-origin check.
- Check `docker compose --env-file .env.portfolio -f deploy/compose.portfolio.yaml ps` for container status. On Windows, `curl.exe -fsS http://127.0.0.1:8322/health` checks API liveness and the same command with `/ready` checks its dependencies. A healthy process can still be unready.
- Keep the same Compose project name, volumes and ignored settings file on restart. If credentials and volumes no longer match, recover the matching credentials or use a separate fresh demonstration project. Do not reset an existing catalogue as a troubleshooting step.
- For a 429, wait for Retry-After. For a temporary 503, check readiness and look for sanitized rate_limit.redis_failure events in the API logs. Stop competing builds, scanners and stress tests before an interactive demo. A successful readiness check cannot guarantee the next request will meet its local 500 ms admission deadline. Use the recording when hosting or local contention would make a live walkthrough unreliable.
- Loss of map tiles leaves the nearby list available. Preserve visible OpenStreetMap attribution and the fictional labels. Stop the services after presenting; the named volumes keep the data.

## Security and verification limits

The approved local release passed 183 Linux backend tests, 17 frontend unit tests and 16 production Chromium tests. The scoped secret scan returned zero findings. Total expenditure was $0. Public cloud deployment remains deferred.

Under the final loopback configuration, three consecutive full live browser runs passed 5/5 in 25.7, 22.6 and 21.6 seconds. Each started after the preceding quota window expired. There were no limiter failure events in those runs. Each verified nearby discovery and fallback, registration, sign-in, favorites, refresh, logout, catalogue filtering, and review publication, cross-session editing, deletion and aggregate synchronization. A separate production browser visit received HTTP 200 from the tile provider, decoded a street tile and synchronized a keyboard-selected marker with the list while attribution remained visible. See the [admission budget comparison and tradeoffs](t26-remediation.md#final-loopback-admission-budget). The following earlier failure remains part of the verification record.

The December 12 local verification used fresh Compose volumes. The launcher migrated to `0007_refresh_sessions` and created 34 cafés, two demo users, six favorites and six fictional reviews. After browser activity and a stop/start, row counts and the catalogue ID checksum matched. Reseeding added zero rows. The Redis launcher now runs the server as PID 1 so it receives SIGTERM. The API, PostgreSQL and Redis each exited with status zero on the corrected shutdown check.

Four of five live Chromium tests passed in the recovered environment. Nearby discovery, catalogue filters and pagination, authentication, favorites, publishing a review and editing it across sessions worked. During deletion, the session lookup returned 503 after the Redis limiter recorded a 252.28 ms command deadline failure. The API received no deletion request and the visible count remained three. This 250 ms run blocked closure at the time. Map marker selection and attribution worked independently; tile rendering was unconfirmed in this run.

Do not expose this configuration to the public internet. The local demo PostGIS image has 27 critical and 315 high package findings; the scanned API builds have 47 high findings. A separate corrected Redis 8 candidate cleared its three high findings and passed local recovery checks. The demo Redis image retains seven high findings. Hosted networking, provider patch levels, branch protection and restore objectives remain unverified. Chromium checks cover keyboard, layout and motion behavior. Physical devices and assistive-technology screen readers still need hands-on verification. The accepted Home mobile Lighthouse median remains 89.

## Free cloud feasibility

Render's free Postgres expires and its free services are intended for previews. Railway advertises free credits and waking services with small volume and memory limits. Vercel Hobby can host a personal frontend; the two datastores still need hosting. Fly offers a time-limited trial. Oracle offers genuine Always Free compute, but low-use instances can be reclaimed, capacity may be unavailable and self-hosting leaves architecture compatibility, patching and restore verification to the operator. No whole-stack zero-cost cloud option has been verified against this project's persistence and reliability requirements. Defer cloud deployment.

[Render](https://render.com/docs/free) · [Railway](https://railway.com/pricing) · [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Fly trial](https://fly.io/docs/about/free-trial/) · [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
