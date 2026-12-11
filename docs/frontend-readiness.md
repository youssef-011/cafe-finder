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
