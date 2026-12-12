# T26 targeted remediation cycle

## Final loopback admission budget

The loopback launcher uses a 500 ms admission deadline. The API default remains 250 ms. Earlier trials below are retained, including the unsuccessful trial that changed the outer deadline alone. This local setting also bounds socket connection and command waits within the same outer budget. Readiness and the separate Google cache keep their original 250 ms deadlines.

The candidate experiment interleaved 250, 500 and 750 ms on one Linux client CPU. Each value received three cold, three warm and three forced-reconnect bursts per condition, each with two instances, a shared real Redis, twenty requests and a quota of three. All 54 bursts yielded three admissions and seventeen denials. A bounded same-CPU competitor supplied contention. These samples alone cannot estimate the benefit of a larger deadline. Earlier failures included 355.50 ms TCP establishment, 438.32 ms event-loop lag and a warm session admission timing out at 252.28 ms. The exact cause of each delay remains uncertain.

| Admission and socket budget | Two controlled 300 ms Redis pauses, observed duration | Two controlled 1100 ms Redis pauses, observed failure latency |
| --- | --- | --- |
| 250 ms | Both failed closed, 251.24 and 251.35 ms | 251.19 and 251.18 ms |
| 500 ms | Both admitted, 333.80 and 385.55 ms | 501.45 and 501.30 ms |
| 750 ms | Both admitted, 368.16 and 368.93 ms | 751.47 and 751.59 ms |

The pause experiment used a warmed connection, a real Redis server pause and a recovery check after each pause. It isolates the budget effect without establishing which component delayed the earlier live requests. The chosen budget accommodates the measured short stalls and returns 503 roughly 250 ms sooner than the 750 ms candidate during sustained unavailability. Relative to the default, an affected request can occupy a connection and an in-flight request slot for roughly 250 ms longer per check. Event-loop scheduling can delay cancellation. The capacity remains 32 connections per limiter pool, with zero command retries. A bearer-protected write can require two sequential decisions at 500 ms each within a 3000 ms frontend upstream fetch, leaving a nominal 2000 ms for the remaining work. There is no end-to-end latency guarantee.

With the implemented configuration, another nine normal and nine contended cold, warm and reconnect bursts enforced the exact quota. All 72 burst histograms and per-phase timing maxima are in the [local deadline measurements](t26-local-deadlines.csv). The earlier production gate and [failed contention trials](t26-redis-rounds.csv) remain open evidence for any public deployment.

**Public release remains blocked.** This cycle retained the 250 ms admission deadline, the 32-connection pool, atomic quota checks, fail-closed behavior and all existing assertions. The local demo can be shown without a hosting subscription. A successful recording is evidence of a working journey, not a reliability guarantee.

## Redis and regression evidence

Three consecutive complete Linux suites on the same source and disposable PostGIS and Redis services passed 182/182 each in 117.60, 129.72 and 105.81 seconds. The previous final run on this code path returned three successes, sixteen denials and one unexpected 503. In this cycle the seeded browser suite also recorded real failures. Preserve all these observations.

The Docker Desktop VM reported eight CPUs and about 7.8 GiB RAM. A diagnostic Linux client pinned to one logical CPU sent twenty concurrent requests through two independently initialized application instances sharing a Redis service. The catalogue response was stubbed to isolate admission time. Each burst had a fresh identity, a limit of three, and a real Redis operation. Cold starts created fresh clients, warm runs kept the pools, and reconnect runs disconnected their sockets. For contention a second process performed bounded CPU work on the same CPU. The host was shared with other verification work, so these are local stress measurements rather than a model of any provider's CPU entitlement.

| Condition (five cold, five warm, five reconnect bursts each) | Exact 3 success / 17 denials | Unexpected 503s |
| --- | ---: | ---: |
| No deliberately competing process | 15/15 | 0 |
| Same-CPU competitor | 13/15 | 18 |
| Same-CPU competitor, one connection pre-opened per instance | 13/15 | 36 |
| Same-CPU competitor, four connections pre-opened per instance | 4/15 | 73 |

Under contention, cold rounds 1 and 4 produced one and seventeen 503s respectively. Maximum observed cold TCP time rose from 116.68 to 355.50 ms, handshake from 6.98 to 30.21 ms, inclusive checkout from 121.46 to 355.73 ms, event-loop lag from 216.65 to 438.32 ms and HTTP completion from 310.38 to 511.81 ms. These are independent maxima; they cannot be summed or subtracted to derive individual request timings. The [per-round record](t26-redis-rounds.csv) includes failures from every pre-opening trial.

The browser run exposed a second failure path: an already-open connection took about 0.05 ms to check out, but admission timed out in the command phase for both session and catalogue policies (251.97 and 250.95 ms elapsed). A connection-only change cannot address those observations. Warm-up did not consistently protect against contention. Readiness already checks Redis; treating it as a promise about future admissions would be incorrect. Separate budgets or a larger overall timeout would alter queue occupancy and fail-closed latency without resolving the observed event-loop stalls. No production policy change is justified by this dataset. The evidence supports sensitivity to client scheduling and cold connection work. The precise share attributable to host scheduling, Docker networking, Redis processing and worker contention remains unknown.

The patched Redis candidate served a separate real API process in Docker. In each of three stop/start cycles two healthy reads returned 200, two outage reads returned 503, and the first two recovery reads returned 200. Liveness stayed 200; readiness moved 200 â†’ 503 â†’ 200. Outage request-pair durations were 521.75, 552.78 and 544.12 ms. Recovery pairs took 34.54, 38.57 and 37.74 ms. The initial harness attempted a connection before Uvicorn was listening; the three recorded cycles began after explicit readiness.

## Image decisions

The [finding register](t26-image-findings.csv) identifies the artifact and digest for each advisory/package/installed-version tuple. Vendor source and status are the scanner database's reported classification. For example, a vendor status of fixed means a fix exists in its advisory record; it does not mean the installed candidate includes it. The CVSS AV, AC, PR and UI fields describe attack vector, complexity, required privileges and user interaction. These are advisory-level preconditions, not proof of an application attack path. Package presence came from image inventory. API process-map observations are a runtime sample; absence from that sample does not preclude later loading. No outstanding risk was accepted.

| Linux/amd64 inventory | Critical | High | Compatibility and decision |
| --- | ---: | ---: | --- |
| Current patched Python 3.12 Trixie API | 0 | 47 | Keep existing code-compatible baseline on hold. |
| Updated Python 3.12 Bookworm API trial | 2 | 69 | FastAPI factory, psycopg and Argon2 imported under the non-root user. Worse scan; reject the substitution. |
| Redis 8 Alpine stock â†’ updated | 0 â†’ 0 | 3 â†’ 0 | BusyBox packages moved from 1.37.0-r30 to r31. Redis command and outage/recovery checks passed. Candidate for further verification; no blanket security approval. |
| PostGIS 17 stock â†’ updated | 6 â†’ 2 | 282 â†’ 116 | Package update upgraded 41 packages and held four back. Initialization failed with extension scripts 3.7.0 and shared library 3.6.4. Reject even though the scan improved. |

The Bookworm trial used the official Python digest 44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 and the same uv lock. The patched Redis artifact was 81adfddc47375b7905b0cd87047cfb1db5dee47aaf2fb3a9f60081c779b0d202; the failed PostGIS artifact was adb367fbdc0f1802a2547b1fc1f361fe4ece2717c74a18fb36282fc227b46683. Trial digests are local artifacts; no registry upload occurred. Counts are package findings, not distinct remotely exploitable defects. Static binary coverage, managed-service patch levels and native extension reachability require additional evidence.

A distroless image is not a drop-in replacement for the current virtual environment. The project requires the Python 3.12 ABI, psycopg's native libraries, Argon2, CA certificates, migrations and a working health probe. A shell-free image could reduce installed packages, but moving native wheels or copying a second Python runtime changes the verification scope. No distroless security improvement or compatibility result is claimed. [Distroless runtime families](https://github.com/GoogleContainerTools/distroless)

## Gate matrix at the earlier remediation checkpoint

| Gate | Evidence in this cycle | State |
| --- | --- | --- |
| Auth, ownership and request protection | Three full Linux suites covered rotation, replay, logout, origin/CSRF boundaries (also covered in web tests), distributed quotas, body limits and reviewer privacy. Role checks passed against the real runtime login. API ran as UID 65532 with a read-only filesystem. | Local checks passed; live browser reliability remains open. |
| Redis and connection budgets | Same-CPU contention and streamed outage evidence above; previous 32-slot pool exhaustion failed closed. | Blocked. Hosted ingress, independent replicas and production TLS remain unverified. |
| Images | Exact candidate inventories and compatibility tests above. | Blocked on API and PostGIS. Corrected Redis merits staged testing only. |
| Recovery and data | Local Compose seeded 34 cafÃ©s; repeat initialization inserted zero additional rows. An independent custom-format backup/transactional restore recovered 34 cafÃ©s. | Local demo verified; production retention and recovery objectives open. |
| Web and portfolio | 17 unit tests and all 16 production Chromium tests passed. Live seeded browser run passed 3/5; publishing a review and returning to the nearby list failed their assertions. UTF-8, synthetic labels and the map fallback remain available. | Recording usable; live demonstration can temporarily fail. |
| Delivery | Database/cache private to Compose, API loopback only. Google remains disabled. Protected-branch proposal, approved hosted identity, provider backups, actual edge limits and licensing checks stay in the existing runbook. | No settings changed; no public release. |

Use the [local portfolio guide](local-portfolio.md) and offline walkthrough for review. The owner subsequently approved that local-only format and deferred hosting. Future hosted work needs a private staging budget, coordinated supported PostGIS binaries, a reviewed API risk decision, and latency evidence on the intended deployment topology. The [final local verification](local-portfolio.md#security-and-verification-limits) closes the revised T26 scope.

### Separate pool-acquisition timings

Two additional instrumented rounds per condition timed pool acquisition excluding the nested establishment interval, by task. Each row shows independent maxima in milliseconds. The async admission deadline is cooperative: a stalled event loop can delay scheduling of the timeout callback itself. It is not a hard wall-clock upper bound.

| Condition | Round | State | 200 / 429 / 503 | Acquisition only | Establishment | Command | Event-loop lag | Request |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| idle | 1 | cold | 3 / 17 / 0 | 30.87 | 160.07 | 1139.2 | 1140.31 | 1470.31 |
| idle | 1 | warm | 3 / 17 / 0 | 0.23 | 0.54 | 82.75 | 109.07 | 125.1 |
| idle | 1 | reconnect | 3 / 17 / 0 | 0.97 | 147.43 | 16.36 | 112.26 | 186.6 |
| idle | 2 | cold | 3 / 17 / 0 | 6.41 | 189.55 | 12.56 | 250.23 | 301.24 |
| idle | 2 | warm | 3 / 17 / 0 | 0.19 | 0.31 | 61.77 | 79.67 | 89.47 |
| idle | 2 | reconnect | 3 / 17 / 0 | 0.14 | 80.73 | 22.87 | 65.04 | 121.14 |
| contention | 1 | cold | 3 / 16 / 1 | 11.24 | 290.09 | 367.81 | 476.41 | 777.74 |
| contention | 1 | warm | 3 / 17 / 0 | 1.72 | 62.19 | 159.97 | 209.6 | 240.98 |
| contention | 1 | reconnect | 2 / 0 / 18 | 1.63 | 340.36 | 30.9 | 260.71 | 360.17 |
| contention | 2 | cold | 2 / 16 / 2 | 15.47 | 432.74 | 55.0 | 683.1 | 681.46 |
| contention | 2 | warm | 3 / 17 / 0 | 0.45 | 35.86 | 92.61 | 116.98 | 146.77 |
| contention | 2 | reconnect | 0 / 17 / 3 | 0.64 | 234.2 | 69.85 | 166.82 | 282.8 |

### Actual local portfolio stack

The verified launcher container recorded image ID `sha256:12678cf5e2f5ba99a8e1135ed172398968f689b420e21a353de3638d1c694afa` for the locally built `cafe-finder-portfolio-api:local`. A repeat build moved the tag to `sha256:3092f69f44901bd443af42303ae9571b413a407799f3be7bece246e602ee5a19`. Offline scans of the exported launcher filesystem and the repeat build each reported 0 critical and 47 high findings. The two datastore digests below are the images actually used by the launcher. The corrected Redis 8 and patched PostGIS candidates were evaluated separately. The application is restricted to loopback. These images remain blocked for public deployment.

| Image | Local digest | Critical | High |
| --- | --- | ---: | ---: |
| Earlier scanned demo API | afe896a1008d957ae6be00f91aff1dcb95e453530a157492a0008e12cf40307a | 0 | 47 |
| demo-db | 01a6a70e41e6c4467c8f55f6063555ed72db2d6662cd0d571040d42eadaeb6f6 | 27 | 315 |
| demo-redis | 7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe | 0 | 7 |

Deduplicated register: 923 artifact/advisory/package/version records, 257 advisory identifiers.
