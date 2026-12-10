---
name: Cafe Finder
description: Urban Coffee Editorial design system and frontend acceptance criteria for a mobile-first Cairo cafe guide.
---

# Cafe Finder Design

## Overview

The confirmed direction is warm, contemporary, and editorial. Discovery should feel like browsing a useful city guide, with enough information to make a decision and enough room to explore. Names, places, and relevant attributes provide the visual interest. The interface should make it easy to move between browsing, evaluating a candidate, and saving it.

T18 approved **Urban Coffee Editorial** and the split hero composition. The type hierarchy, warm architectural photography, and cream-and-olive palette connect the landing page with the discovery app. The [visual decision record](docs/design-decisions.md) holds the three references, the rationale, and individual page compositions. The values and behaviors below specify the system for implementation and browser verification in the frontend tasks.

## Colors

- Reserve the highest visual emphasis for the current action, selected cafe, or important feedback. Keep base surfaces quiet and ensure cafe content remains legible over or beside a map.
- Target WCAG 2.2 AA. Verify at least 4.5:1 contrast for normal text, 3:1 for large text, and 3:1 where required for meaningful controls, icons, and focus boundaries. Pair color with text or shape for selection, errors, saved state, rating provenance, and fictional-content labels.

| Token | Value | Role |
| --- | --- | --- |
| `canvas`, `surface` | `#F5F1E8`, `#FFFCF6` | Cream page and light reading surface |
| `ink`, `muted-ink` | `#24231F`, `#605A50` | Primary and secondary text on canvas or surface |
| `primary`, `primary-hover` | `#43513D`, `#353F30` | Olive actions with cream labels |
| `link`, `focus` | `#364630`, `#244FA0` | Underlined links and a visible keyboard outline |
| `clay`, `clay-ink` | `#A65D40`, `#84452F` | Decorative accents and higher-contrast clay text on cream or selected pin fill |
| `sand`, `control-border` | `#D8C9B7`, `#807466` | Quiet inset fill with ink text, and field or control outlines on light surfaces |
| `error-ink`, `error-surface` | `#8C2E26`, `#FBECE8` | Error panel or field feedback with explicit text |
| `warning-ink`, `warning-surface` | `#62430B`, `#F8EDCD` | Rate limit or temporary advisory with an action |
| `success-ink`, `success-surface` | `#2F4C35`, `#EBF2E7` | Confirmed mutation with a short status message |

Calculated sRGB contrast for solid token pairs:

| Pair | Ratio | Application |
| --- | ---: | --- |
| Ink on canvas / surface / sand | 13.95 / 15.36 / 9.70 | Body copy and labels |
| Muted ink on canvas / surface | 6.06 / 6.67 | Secondary copy |
| Cream on primary / primary hover | 7.50 / 9.78 | Filled action labels |
| Links on canvas / surface / sand | 8.98 / 9.88 / 6.24 | Underlined navigation and text links |
| Clay ink on cream | 6.48 | Accent text or inverse pin glyph |
| Control border against canvas / surface | 4.04 / 4.45 | Field outline |
| Focus against canvas / surface / sand | 6.90 / 7.59 / 4.80 | Focus on light surfaces |
| Error / warning / success on corresponding surfaces | 7.21 / 7.73 / 8.33 | Status text and icons |

Clay on cream measures 4.37:1, and muted ink on sand measures 4.21:1. Use clay ink for small accent text and ink for secondary labels on sand. Use a cream inner halo and blue outer ring on dark controls, and check the edge contrast separately on map imagery. Composite backgrounds and focus indicators require verification on the rendered interface. [WCAG text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) · [WCAG non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)

## Typography

- Use a consistent hierarchy led by cafe names, followed by location and decision-making information. Give body copy and controls an easy-to-read scale, with primary text that remains usable at 200% zoom. Keep the number of type roles small.
- Check Latin and Arabic coverage together before selecting a type pairing. Use logical alignment and spacing, preserve source spelling, and isolate names and addresses with `dir="auto"` or equivalent bidirectional markup. Let long labels wrap. Keep distances and prices readable alongside mixed-direction text.

Use **Fraunces** for the editorial wordmark and display headings, **Manrope** for interface text and catalogue rows, and **Noto Sans Arabic** for Arabic glyphs. Fraunces supplies the reference's strong editorial headline, while Manrope carries small labels and numerical metadata with a consistent UI voice. Use a single sans family for Arabic names within headings and body text, with no forced tracking or capitalization on Arabic runs. [Fraunces license](https://raw.githubusercontent.com/google/fonts/main/ofl/fraunces/OFL.txt) · [Manrope license](https://raw.githubusercontent.com/google/fonts/main/ofl/manrope/OFL.txt) · [Noto Sans Arabic license](https://raw.githubusercontent.com/google/fonts/main/ofl/notosansarabic/OFL.txt) · [Arabic subset metadata](https://raw.githubusercontent.com/google/fonts/main/ofl/notosansarabic/METADATA.pb)

| Role | Phone / wide size | Weight | Line height |
| --- | --- | ---: | ---: |
| Landing display | 42 / 72 px | 600 | 1.05 |
| Page heading | 32 / 48 px | 600 | 1.12 |
| Section heading | 24 / 32 px | 600 | 1.2 |
| Row name | 18 / 20 px | 650 | 1.4 |
| Body and fields | 16 px | 400 | 1.55 |
| Metadata | 14 px | 500 | 1.45 |
| Control label | 16 px | 650 | 1.4 |

Use relative CSS sizes and fluid display interpolation. Give Arabic names at least 1.5 line height, including in headings, to accommodate joined glyphs and marks. Set `lang="ar"` where the content language is known, isolate mixed-direction runs with `<bdi dir="auto">`, and keep units and numbers as adjacent isolated content. Verify joining, fallback, punctuation, and wrapping with Arabic-only and mixed examples such as `مقهى النيل – Nile Cafe` in a 360 px row and at 200% zoom.

The three families use SIL Open Font License 1.1. When bundling fonts, carry the source copyright and license notices. Self-host compressed WOFF2 subsets with `font-display: swap`. The sampled upstream Latin subsets measured 17.7 KiB for Fraunces 600 and 24.0 KiB for Manrope. Use one Noto Sans Arabic 500 subset at launch, measured at 51.9 KiB, and use size and spacing for Arabic hierarchy. Preload the critical Latin face for each route and fetch the Arabic subset when required by the content. Use Georgia for the initial serif fallback and a system sans with Arabic shaping for the initial sans fallback. Verify route-level transfers, layout shift, glyph shaping, and fallback line boxes in T19. The composition boards show approximate type styling, since their lettering is baked into a raster image.

## Layout

Begin at 360 px. Build hierarchy through alignment, spacing, typography, and sensible reading order. Let names and addresses wrap without covering actions. At wider sizes, give the map and results more space without changing their reading or keyboard order.

Use spacing steps of 4, 8, 12, 16, 24, 32, 48, 64, and 96 px. Phone layouts use four columns and 16 px outer gutters, tablet layouts from 768 px use eight columns and 24 px gutters, and wide layouts from 1024 px use 12 columns and at least 32 px gutters. Center main content within 1200 px. Keep neighboring section edges aligned. Use 48–64 px between phone sections and 64–96 px on wide screens. Favor 65 characters or fewer per body line. Use a split Explore view when the list can retain roughly 360 px of readable width. Let the layout reflow with zoom, text size, and safe-area insets.

Proposed information architecture and navigation:

- **Discover** starts with nearby results or catalogue search. Keep those query modes distinct. A user should be able to change the search area or search parameters deliberately, open a result, and return to the same context.
- **Cafe details** show the essentials first, then available amenities, separately labeled ratings and reviews, and a save action. Show a visible fictional label wherever a demo cafe or seeded fictional review appears. Keep OpenStreetMap attribution visible and readable next to relevant map or catalogue content. See the [data provenance and license notes](apps/api/README.md#cairo-demonstration-seed).
- **Favorites and account** give signed-in users a stable way back to saved places. Keep sign-in and registration reachable from a requested protected action. Return only to a validated internal destination. Require clear feedback before claiming that a save, removal, or review write succeeded.

For the nearby screen, PLAN calls for a map and a result list with a bottom sheet on phones. The proposed interaction uses a shared result set and coordinated selection between pins and rows. For manual location, offer a known Cairo area as a search origin or a deliberately selected map point. This requires only coordinates. Keep the result list usable and catalogue search available if the map fails. Provide buttons and keyboard controls for map and sheet actions that would otherwise depend on dragging or gestures. Avoid automatically issuing a new nearby request for every pan, keystroke, or intermediate zoom change.

## Elevation & Depth

Use borders and spacing to establish normal grouping. Reserve elevation for elements that overlap other content, such as the mobile sheet or a dialog. Keep focused items and attribution visible when an overlay opens. Respect reduced-motion settings. Use brief purposeful transitions in the project's 150–400 ms range for changes such as opening a sheet or selecting a result. Under reduced motion, remove nonessential animation and use immediate state changes where possible.

Use 1 px rules for fields and row separators, with `control-border` for meaningful outlines. Give the sheet and dialogs a single soft shadow, starting at `0 8px 24px rgb(36 35 31 / 16%)`. Use 150 ms for discrete control feedback, 220 ms for row or pin selection, and up to 280 ms for an explicit sheet transition. A one-time landing entrance may use 220 ms of restrained opacity and translation, with the action visible immediately and no interaction delay. Keep photo and type compositions static during scroll.

## Shapes

Use a restrained corner language. Let rows, dividers, and alignment carry most catalogue organization. Make interactive targets easy to hit without forcing every item into a separate rounded container.

Use square frames and rows, 4 px corners on controls, and 12 px on the top edges of sheets. Circular geometry identifies map points and round icon hit areas. Use a small set of 20–24 px stroke icons with consistent weight and recognizable shapes. Target 44 × 44 CSS px for interactive controls. Give icon-only controls an accessible name and pair key actions with visible labels where space allows.

## Components

| Component | Treatment and states |
| --- | --- |
| Buttons and links | One olive primary action, a light outline secondary action, and underlined text links. Give pressed, pending, disabled, and keyboard focus states distinct treatments. Keep keyboard focus visible against both the control and its surrounding surface. |
| Inputs and filters | Keep persistent labels, valid range hints, and inline errors. Use clearly labeled button or checkbox states for filters, with a check or outline as well as fill. Reserve space for validation and expose a clear-filters action when active. Nearby controls cover origin and radius. Tag, price, rating, and sort apply to catalogue search under the documented query rules. |
| Navigation | Keep a slim masthead with a single consistent action on the landing. In the app, identify the current destination in text and programmatically. Keep Discover and Favorites reachable at small widths without hiding the main result action behind a menu. |
| Catalogue row | Show cafe name, address, and decision-making metadata with a consistent grid. Place returned distance on the trailing edge, separated from the bidirectional name. Show known price level, rating origin, and relevant tags. Use plain text such as “Price unavailable” where missing data matters to the decision. Use an optional verified image slot and a separate named save control beside the detail link. Keep the fictional label visible even in compact rows. |
| Map markers | Use olive pins with a light outline by default. Give the selected marker a clay-ink fill, larger outline or distinct glyph, and an accessible name tied to the matching selected row. Use a light/dark boundary pair on variable basemaps and check the real map under the attribution and sheet overlays. Location, selection, and browser focus each need distinct cues. The list provides all essential selection and navigation actions. |
| Status and feedback | Use a static or reduced-motion skeleton matching the row grid, with one accessible loading announcement. Empty views explain which query or list is empty and offer a relevant next action. Show `429` as a wait using `Retry-After`, and `503` as temporary unavailability with manual retry. Preserve current data and form values where safe. Confirm outcomes only after the server responds and avoid announcing every timer tick. |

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
