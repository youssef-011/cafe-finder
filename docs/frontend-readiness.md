# T24 frontend readiness

The Impeccable web audit covered the existing discovery, detail, authentication, account and favorites interfaces. Its implementation-integrity verdict is **pass** for the approved Urban Coffee Editorial direction. The local detector scanned 32 source files. Its rendered registration check at 360 px flagged the cream background. The exact color is the approved canvas token. The report retains that advisory as a false positive.

| Dimension | After fixes (/4) | Evidence and limits |
| --- | ---: | --- |
| Accessibility | 3 | Keyboard and reduced-motion journeys, password feedback, mixed-direction content, attribution and primary-action contrast have Chromium coverage. A physical-device and screen-reader pass remains valuable. |
| Performance | 3 | Leaflet loads on demand, the hero uses Next Image, and entrance animations use opacity or transforms. Field performance and Lighthouse belong to T25. |
| Theming | 3 | Shared cream, ink and olive tokens and local fonts carry through the routes. Leaflet's controls retain their own chrome; the search circle duplicates palette values in code. |
| Responsive design | 3 | Saved rows are exercised at 100% and 200% root text size at 360, 768 and 1280 px. Dense pins can overlap; full list mode gives access to every result. |
| Implementation integrity | 4 | The split hero, distance-ordered list, explicit Cairo search origin, separate rating sources and visible fictional labels express the documented product. |

**Total: 16/20 (Good).** This is a scoped engineering assessment, not an accessibility certification.

## Findings and fixes

| Priority | Finding | Resolution |
| --- | --- | --- |
| P1 | A valid, long, unbroken cafe name forced the favorites row's Remove action outside the viewport. The pre-fix test failed at all three widths. | Saved names wrap inside their flex item. Phone rows put Remove below the details; wider rows keep it beside them. The test checks reflow and keyboard access with enlarged text. See [saved rows](../apps/web/src/features/account/account.css) and [breakpoint tests](../apps/web/tests/browser/readiness.spec.ts). |
| P2 | A password-length failure left focus on submit and supplied only a general status. Readers returning to the field could miss the error. | The form focuses the password, marks it invalid, and links the field to its error until the user edits it. See [auth form](../apps/web/src/features/account/account.tsx) and [keyboard test](../apps/web/tests/browser/account.spec.ts). |
| P3 | Default map controls and overlapping numbered pins are visually busier than the adjacent editorial list. | Keep marker sizing, accessible clustering and map styling in the [approved polish backlog](design-decisions.md#approved-final-frontend-polish). |

## Verification notes

Verification surfaced two test-harness issues after reproducing the favorites defect. At 360 px, focusing an already-focused Remove button after increasing text size did not exercise keyboard navigation; the regression now tabs from the cafe link at each size. The first live attribution check sampled a viewport coordinate without ensuring the link was on screen after resize. It now scrolls the link into view before checking the element under its center. Both checks keep their original visibility requirements.

## Capability inventory

- **Discovery and reading.** Choose a district, use device location, adjust radius, pan and search the map, or browse and paginate the list. Details distinguish catalogue ratings, community averages and unknown values. People can read paginated reviews with escaped text.
- **Accounts.** Registration, sign-in, session recovery, sign-out, saving and removing favorites, and publishing reviews use the existing same-origin handlers.
- **Functionality gaps.** The backend supports catalogue search by prefix or tag, price and rating filters, and owner-only review updates and deletion. These have no frontend workflow. Public reviews omit author identity, so cross-device ownership needs an explicit contract before offering management controls. These are product decisions outside the breakpoint audit.
- **Map evidence.** The seeded browser check deliberately blocks street tiles. Markers, results, the unavailable-map message and linked OpenStreetMap attribution remain available. The three temporary screenshots document this fallback. They do not verify production tile availability, partial tile recovery or physical touch gestures.
- **Next phase.** Review brand mark, navigation, footer, catalogue hierarchy, control styling, dense markers and mobile consistency in T25. Keep future search functionality distinct from styling existing controls. Live Google enrichment remains disabled and the [T26 deployment gates](architecture.md#mandatory-t26-pre-deployment-gates) remain open.

T25 follow-up: the [web catalogue and review workflows](../apps/web/README.md#catalogue-search-and-reviews) now address the search and ownership gaps recorded in this T24 snapshot. The final human review approved the visual design, catalogue search, filters, pagination and owned-review management.

### T25 mobile performance review

Three sequential cold mobile Lighthouse runs used the same production build, local Chrome, and isolated seeded API for both routes. Home scored 89, 88, and 92 (median 89). The seeded café detail page scored 91, 91, and 94 (median 91). The final review accepted the Home median of 89 as an exception to the target of 90. These are local lab measurements.

| Route and metric | Run 1 | Run 2 | Run 3 |
| --- | ---: | ---: | ---: |
| Home LCP (ms) | 3469.58 | 3324.29 | 3095.28 |
| Home TBT (ms) | 150.00 | 210.50 | 140.50 |
| Detail LCP (ms) | 3158.75 | 3019.13 | 2800.46 |
| Detail TBT (ms) | 192.85 | 192.00 | 144.31 |

All six runs scored 100 for accessibility, 96 for best practices, and 100 for SEO.

| Median metric | Home | Café detail |
| --- | ---: | ---: |
| Largest contentful paint | 3.32 s | 3.02 s |
| Total blocking time | 150 ms | 192 ms |
| Cumulative layout shift, rounded | 0.000 | 0.000 |

The hero photograph was the largest paint on Home in every run. The café name was the largest paint on Detail. The shared JavaScript chunk accounted for 564–852 ms of Lighthouse-attributed scripting on Home. That figure includes framework execution and does not isolate React hydration. The two primary font transfers were approximately 18 and 25 kB. This build defers map mounting until discovery approaches the viewport and separates account navigation from review-management code. Home blocking time improved from the previously recorded 470 ms, while median largest paint was slower than the previous single 2.2 s result. The measurements do not establish which individual change caused either difference.
