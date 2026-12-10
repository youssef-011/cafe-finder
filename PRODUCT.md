# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Cafe Finder serves Cairo residents, especially university students and young professionals. They need a cafe nearby that fits what they plan to do: study or work remotely, meet friends, relax, or explore a new part of the city. Location, known amenities, price level, and available ratings can each change their choice.

Distance alone leaves people comparing places that suit different needs. Sparse listings make the decision harder when a price, rating, or amenity is unknown. The catalogue should let someone make a choice with the information available and see where that information stops.

## Product Purpose

Help people find a nearby cafe that fits their occasion. A successful visit ends with a candidate the visitor understands well enough to choose or save. Discovery and comparison are public. An account adds a personal favorites list and the ability to write and manage reviews.

## Positioning

Cafe Finder is a mobile-first Cairo cafe guide. It pairs distance-based discovery with an independently sourced catalogue, amenity tags, optional price and catalogue rating filters, and separately identified community reviews. The demonstration illustrates these journeys with documented coverage and provenance.

## Operating Context

The initial interface is English. Preserve available Arabic names and addresses as supplied, support mixed-direction text, and keep interface strings and direction-sensitive layouts ready for localization. Full Arabic translation and a language switcher are outside the initial release scope.

Proposed journeys for the web app:

- **Discover nearby.** Ask for location after an explicit action, with a manual fallback when permission is denied or location is unavailable. Compare nearby cafes by distance, then open the detail page to evaluate amenities, prices, and rating sources.
- **Search the catalogue.** Search a known name prefix or amenity tag, narrow the results with supported filters, and open a result. Keep search usable independent of location access.
- **Save a cafe.** Begin saving from a public cafe surface, sign in or register if needed, and return to the cafe. Revisit saved places from the personal favorites view.
- **Read or contribute a review.** Read the app rating summary and public reviews on a cafe detail page. Sign in to write a review or manage your own review, preserving any in-progress text through recoverable errors.

## Capabilities and Constraints

- Nearby takes latitude and longitude in degrees plus an inclusive radius of 1–50,000 meters. Results are ordered by distance in meters. Search takes a case-insensitive literal name prefix or exact amenity tag, with optional minimum catalogue rating, exact price level, and name or rating order. Both can return `next_offset`. The nearby endpoint has no amenity, price, or rating filter. Keep those controls in catalogue search and label the change in scope when switching modes.
- The app uses an independent catalogue. Treat missing ratings, price levels, and tags as unknown. Keep catalogue ratings, app review averages and counts, and any future live provider data distinct. There is no live inventory, opening-hours lookup, or external discovery in the launch plan.
- The API supports registration, login, access-token refresh, account retrieval, favorites, and one review per signed-in user per cafe. Review mutations are ownership-checked by the API. Public review payloads omit reviewer identity. Ownership-aware UI must use supported evidence such as a review ID returned to the current browser after a write. A reliable cross-device “my review” affordance is an open API decision.
- Browser requests use same-origin Next.js Route Handlers. The server keeps access and refresh tokens in host-only `HttpOnly`, `Secure`, `SameSite=Lax` cookies and forwards Bearer credentials only from the server. Check the exact origin on unsafe methods and require a session-bound CSRF token for authenticated mutations. Follow the forwarding, redaction, caching, and trusted-proxy requirements in the [architecture notes](docs/architecture.md#same-origin-browser-integration).
- Preserve `429` and `Retry-After` to show when the user can retry. Treat `503` as temporary unavailability and preserve form input and the last confirmed state. Render review text as escaped plain text. API behaviors are defined by the [endpoint reference](apps/api/README.md#endpoint-reference).
- Launch discovery and catalogue details work without Google. All seeded Google place IDs are null. Keep live enrichment disabled pending explicit approval and verification of billing, quotas, attribution, and storage. All [mandatory T26 gates](docs/architecture.md#mandatory-t26-pre-deployment-gates) apply.

## Brand Commitments

Cafe Finder should feel sophisticated and approachable, warm and contemporary, with the editorial sensibility of modern cafe culture and city exploration. Use clear, welcoming language. Make the coverage and confidence of the information easy to understand.

## Evidence on Hand

The [demonstration catalogue](apps/api/README.md#cairo-demonstration-seed) has 34 cafes across Zamalek, Downtown, Maadi, Heliopolis, and Nasr City. Its 24 mapped records come from an OpenStreetMap snapshot under ODbL 1.0. Preserve visible linked OpenStreetMap contributor attribution and access to the licensed snapshot. The other 10 cafes and six seeded reviews are fictional. Identify them at the point of display. The fixtures illustrate product behavior and provide no evidence of current business status, ratings, prices, or endorsements.

## Product Principles

- Put suitability alongside proximity so users can judge the trade-off for themselves.
- Keep discovery public. Ask people to sign in when they choose to save or contribute.
- Make provenance, missing data, and demo content visible where people make decisions.
- Keep discovery useful without location permission, a working map, or external enrichment.

## Accessibility & Inclusion

Use a mobile-first web layout beginning at 360 px. Keep all discovery and account journeys usable with a keyboard, screen reader, zoom, and reduced motion. The result list provides the complete accessible path to cafe details. Preserve original Arabic text and isolate mixed-direction names and addresses from adjacent prices, punctuation, and distances.
