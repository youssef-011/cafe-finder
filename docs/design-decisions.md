# T18 visual direction

## Decision

Urban Coffee Editorial and its split landing hero were approved for Cafe Finder. The cream reading column makes the scope and primary action visible before the photograph. The architecture gives the guide a sense of Cairo without suggesting that it represents a single cafe. Olive controls, ink typography, and thin rules translate directly into utilitarian map controls and catalogue rows. The mobile composition puts the action above a single cropped image.

The [design system](../DESIGN.md) specifies the proposed implementation values and interaction rules. The [product foundation](../PRODUCT.md) governs capabilities, audience, and evidence. Detailed markup, browser behavior, and asset selection belong to the corresponding frontend tasks.

## Reference directions

All three boards were generated with the built-in image generator from the design brief. Their photography and map drawings are synthetic composition studies. They depict no verified venue or geography, and their visualized controls carry no additional product commitments. Keep these boards in documentation, outside public app assets.

| Direction | Reference | Composition and trade-off |
| --- | --- | --- |
| **Urban Coffee Editorial** | [Desktop and mobile board](design-references/urban-coffee-editorial.png) | An editorial split places the headline and olive action beside a warm architectural frame, with a schematic map-and-list section below. The layout can stand on its own when photography is unavailable. Use the board's crop and alignment. Use the specified interface font, provenance treatment, and accessible tokens for implementation. |
| Street Atlas | [Desktop and mobile board](design-references/street-atlas.png) | Cobalt markers, a geometric sans, and a large schematic street plan make the discovery mechanism immediate. That emphasis is useful on Explore. As the landing identity it has less of the warmth and occasion-led browsing the brief calls for. |
| The Courtyard | [Desktop and mobile board](design-references/the-courtyard.png) | A wide courtyard image and a burgundy reading band create a strong hospitality tone. The venue-like emphasis makes a discovery service harder to recognize at first glance, and panoramic photography puts more pressure on the mobile crop and image budget. |

## Page compositions

**Kind and action.** A consumer discovery app with a photo-led editorial landing. The main action is **Explore cafes**. Use the product UI for discovery and real, attributable photography for mood and location when available. The voice is observant and plain, with specific descriptions and clear actions. Keep copy aligned to the public catalogue and its documented limits. [API endpoint reference](../apps/api/README.md#endpoint-reference)

| Surface | Composition |
| --- | --- |
| Landing | Spare masthead, then a desktop 5/7 split with a short heading, one explanatory line, and one olive action beside one architectural frame. Use the approved T20 headline “Find your kind of café.” and identify Cairo in the supporting copy. Follow with one map-and-list discovery section on the same content edges. Keep relevant provenance visible. On phones, stack the action before a deliberate image crop. Let the section grow with text zoom. |
| Explore and nearby | Start with a compact location or catalogue search control and the current scope. Nearby displays origin and radius. Catalogue search displays name or tag and can reveal applicable price and rating filters. Keep one visual priority per viewport. Present results in ruled rows with clear names and aligned distances where returned. |
| Map and list | Use a wide map pane alongside a scrolling result list on desktop. On phones, begin with a partial list sheet over the map, expose named expand/collapse actions, and provide a full list mode. Keep attribution and the selected pin visible. Choosing a row or pin updates one shared selection. Offer an explicit search-area action before querying a moved map. |
| Cafe detail | Lead with a large name, address, and Save action. An eligible venue image may sit beside the title on desktop and below the essentials on phones. Follow with known amenities, separate catalogue and app rating lines, then reviews. Use a type-led detail page when a verified venue photo is unavailable. |
| Favorites | Use a personal reading-list layout. The page title and saved rows share the catalogue grid, with an explicit removal control and an Explore link in the empty state. Keep the list intelligible without map or photography. |
| Authentication | Use a single compact form with persistent labels, clear field errors, and one primary action. Keep the return path to the protected action visible in copy. Show loading and failure without removing fields, and enable password managers and paste. |
| Reviews | Keep the average and count above the flat chronological thread. Use an explicitly labeled 1–5 radio group and optional text field for review entry. Put edit and delete actions behind verified ownership evidence and confirm destructive deletion. Keep fictional labels alongside synthetic reviews and render comments as escaped text. |
| Mobile navigation | Keep Explore, Favorites, and Account actions reachable in a short labeled shell. If a bottom navigation bar is used, reserve its space and the safe-area inset so it cannot cover the result sheet, attribution, submit controls, or keyboard focus. Keep a consistent exit from search, details, and forms. |

## Image sourcing and implementation review

Use warm natural light and architectural details such as window frames, stone, tile, and street-level perspective. Compose for a deliberate desktop crop and a separate mobile crop. Keep functional text on solid backgrounds. For an actual venue, record the source URL or commission, creator, usage license or permission, and the match to the listed business. Use a visible “Illustrative image” label for any decorative synthetic or generic scene that could be understood as a photograph of a real place. Display a neutral, typography-led layout for listings without verified photographs. Keep OpenStreetMap contributor attribution and licensed snapshot access distinct from image credits. [Catalogue provenance](../apps/api/README.md#cairo-demonstration-seed)

The approved landing reference fixes the composition before code. Future review should compare the built page with the reference at representative desktop and phone sizes, then check zoom, text wrapping, focus, and image loading. Follow the repository's Next.js and same-origin API architecture. Keep public deployment subject to the [mandatory T26 gates](architecture.md#mandatory-t26-pre-deployment-gates).

## Approved final frontend polish

T24–T25 will refine the brand mark, navigation, footer, mobile consistency, search and filter controls, catalogue hierarchy, and purposeful micro-interactions. Review marker sizing and overlap, accessible clustering where appropriate, and calmer map styling within provider licensing and usage terms.
