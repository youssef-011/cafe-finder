---
name: Cafe Finder
description: Product-level design principles and frontend acceptance criteria for a mobile-first Cairo cafe guide.
---

# Cafe Finder Design

## Overview

The confirmed direction is warm, contemporary, and editorial. Discovery should feel like browsing a useful city guide, with enough information to make a decision and enough room to explore. Names, places, and relevant attributes provide the visual interest. The interface should make it easy to move between browsing, evaluating a candidate, and saving it.

The principles below guide the frontend proposals. T18 will select the visual direction and record its rationale before T19 turns approved choices into tokens. Palette values, typefaces, imagery, and component styling remain open for that decision.

## Colors

- Reserve the highest visual emphasis for the current action, selected cafe, or important feedback. Keep base surfaces quiet and ensure cafe content remains legible over or beside a map.
- Target WCAG 2.2 AA. Verify at least 4.5:1 contrast for normal text, 3:1 for large text, and 3:1 where required for meaningful controls, icons, and focus boundaries. Pair color with text or shape for selection, errors, saved state, rating provenance, and fictional-content labels.

## Typography

- Use a consistent hierarchy led by cafe names, followed by location and decision-making information. Give body copy and controls an easy-to-read scale, with primary text that remains usable at 200% zoom. Keep the number of type roles small.
- Check Latin and Arabic coverage together before selecting a type pairing. Use logical alignment and spacing, preserve source spelling, and isolate names and addresses with `dir="auto"` or equivalent bidirectional markup. Let long labels wrap. Keep distances and prices readable alongside mixed-direction text.

## Layout

Begin at 360 px. Build hierarchy through alignment, spacing, typography, and sensible reading order. Let names and addresses wrap without covering actions. At wider sizes, give the map and results more space without changing their reading or keyboard order.

Proposed information architecture and navigation:

- **Discover** starts with nearby results or catalogue search. Keep those query modes distinct. A user should be able to change the search area or search parameters deliberately, open a result, and return to the same context.
- **Cafe details** show the essentials first, then available amenities, separately labeled ratings and reviews, and a save action. Show a visible fictional label wherever a demo cafe or seeded fictional review appears. Keep OpenStreetMap attribution visible and readable next to relevant map or catalogue content. See the [data provenance and license notes](apps/api/README.md#cairo-demonstration-seed).
- **Favorites and account** give signed-in users a stable way back to saved places. Keep sign-in and registration reachable from a requested protected action. Return only to a validated internal destination. Require clear feedback before claiming that a save, removal, or review write succeeded.

For the nearby screen, PLAN calls for a map and a result list with a bottom sheet on phones. The proposed interaction uses a shared result set and coordinated selection between pins and rows. For manual location, offer a known Cairo area as a search origin or a deliberately selected map point. This requires only coordinates. Keep the result list usable and catalogue search available if the map fails. Provide buttons and keyboard controls for map and sheet actions that would otherwise depend on dragging or gestures. Avoid automatically issuing a new nearby request for every pan, keystroke, or intermediate zoom change.

## Elevation & Depth

Use borders and spacing to establish normal grouping. Reserve elevation for elements that overlap other content, such as the mobile sheet or a dialog. Keep focused items and attribution visible when an overlay opens. Respect reduced-motion settings. Use brief purposeful transitions in the project's 150–400 ms range for changes such as opening a sheet or selecting a result. Under reduced motion, remove nonessential animation and use immediate state changes where possible.

## Shapes

Use a restrained corner language. Let rows, dividers, and alignment carry most catalogue organization. Make interactive targets easy to hit without forcing every item into a separate rounded container.

## Do's and Don'ts

- Show loading where work is happening, with stable layout and an accessible status. Distinguish an empty catalogue search, an empty nearby radius, location denial, and an empty favorites list. Give each a next action supported by the current view.
- Preserve the last confirmed results while refreshing where appropriate. Use `Retry-After` for a `429`, show a clear temporary-unavailability state for `503`, and retain recoverable form input. Show success only after a confirmed write. Announce updates without moving focus unnecessarily and avoid automatic mutation retries.
- Use semantic landmarks, real controls, descriptive labels, visible focus, and programmatic form errors. Keep dialogs dismissible by keyboard and restore focus on close. Make map and sheet contents usable at zoom and on touch, with generously sized targets. Avoid conveying map selection, validation, or availability by color alone.
- Avoid generic admin dashboard grids, decorative statistics, repetitive cards, excessive gradients, frosted overlays, unnecessary effects, and gratuitous animation. Avoid invented venue photos, faux live indicators, and claims about unknown amenities or operating hours.

### Acceptance criteria for frontend tasks

The [project plan](PLAN.md) defines the scope of each task. Check the applicable criteria as those tasks are implemented.

| Task | Acceptance check |
| --- | --- |
| T19 | Build the shell and tokens from the approved T18 direction. Check keyboard navigation, visible focus, 360 px reflow, original Arabic text, and the English-first localization structure. Use the [same-origin architecture](docs/architecture.md#same-origin-browser-integration) for API integration. |
| T20 | Exercise location permission, denial, and manual fallback. Verify coordinated pins and list selection, a usable list without the map, meter-based nearby queries with named coordinates, and pagination using `next_offset`. If the screen links to catalogue search, make the change in query scope clear. Verify attribution, demo labels, and recovery states. |
| T21 | Verify cafe details, unknown prices and ratings, independent catalogue ratings versus app review summaries, escaped review text, and fictional review labels. Cover no reviews, missing cafe, and a transient failure. Keep live Google details disabled and support the detail page without it. |
| T22 | Verify sign-in, registration, returning to an internal destination, refresh, favorites add/remove/list, and the authentication handoff from review controls. Test untrusted origins, expired sessions, `429` with `Retry-After`, and `503`. Use HttpOnly cookies and CSRF validation. Keep raw tokens out of browser storage and client responses. Respect API ownership checks and avoid inferring reviewer identity from public data. |
| T23 | Check transitions and sheet interactions using normal and reduced motion. Confirm focus, scrolling, and access to actions across state changes. |
| T24–T25 | Check at 360, 768, and 1280 px, including keyboard, zoom, mixed-direction text, empty/loading/error/success states, and attribution visibility. Review performance and Lighthouse results with map loading and slow or unavailable API responses. |

Public deployment requires all [mandatory T26 gates](docs/architecture.md#mandatory-t26-pre-deployment-gates), including verification of data attribution, synthetic-data labels, Google restrictions, and security and reliability controls.
