# Accessibility: audit against the VA standard, and the remediation plan

Recorded 2026-12-06 at commit `9f4d2c0`. Owner tasks continue workstream A's numbering
(`claude-code/WORKSTREAM-A-STATE.md`); A4, A9 and A10 are the tasks already open there.

## The two standards

| | This site today | VA.gov |
| --- | --- | --- |
| Conformance target | WCAG 2.1 AA (`axeTags` in `docs/a11y/routes.json`: `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`) | WCAG 2.2 AA and Section 508, described as a minimum ([design.va.gov/accessibility](https://design.va.gov/accessibility/)) |
| Automated scan | axe-core 4.12.1 in Playwright, 41 route entries, 3 widths, both themes, forced colours, 16 interactive states: 357 scans on every push (ADR-0039) | axe-core via Cypress on every component variation, plus the axe DevTools extension |
| Colour | Every declared token pair computed in both themes: 55 pairs, 110 checks, 0 failures (`docs/verification/contrast.json`, ADR-0042) | Contrast against backgrounds and adjacent elements |
| Zoom and reflow | No horizontal scroll at 320 CSS px (1.4.10, also 1280 at 400%) and at 1280 zoomed to 200% (1.4.4), `make shots` | Content zoom and reflow test |
| Keyboard | Keyboard map, dialog focus return, preview Tab/Escape behaviour asserted in Playwright | Keyboard-only navigation test |
| Screen readers | None recorded | Required: VoiceOver with Safari (macOS), JAWS with Chrome (Windows), NVDA with Edge (Windows). Also: VoiceOver with Chrome (macOS), TalkBack with Chrome (Android), VoiceOver with Safari (iOS) |
| Other input | None recorded | macOS Voice Control, Windows Voice Recognition, mouse-only, touch-only, zoom and magnification |
| Devices | Desktop Chromium in CI | Real devices; Android Chrome and iOS Safari required |
| Published statement | None (task A10; `guide/09` says no conformance is claimed) | Section 508 / accessibility statement |

Sources: [design.va.gov/accessibility](https://design.va.gov/accessibility/),
[Accessibility testing for design system components](https://design.va.gov/accessibility/accessibility-testing-for-design-system-components),
[Prepare for an accessibility staging review](https://depo-platform-documentation.scrollhelp.site/collaboration-cycle/prepare-for-an-accessibility-staging-review).

## Audit, 2026-12-06

### Method

The reader and API run locally on the CI fixture corpus (`make ci-data`: Title 16 at 119-99 and
119-102not101, the classification slices, the `provenance/store` layer sets), with no OpenSearch, so
the two search-results routes were not scanned. The deployed site was not scanned: it answers an
automated browser with a Cloudflare challenge.

1. axe-core 4.12.1 with `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`, **`wcag22aa`** and
   `best-practice`, over every `/app` route in `routes.json` except search results, plus every guide
   chapter: 46 routes × 320 and 1280 px × light and dark = 184 scans.
2. Focus visibility and **WCAG 2.4.11 Focus Not Obscured (Minimum)**: Tab forward 400 stops and
   Shift+Tab backward 250 stops from the footer, at 375, 700 and 1280 px, on `/app/design`, a guide
   chapter, `/app/404`, the section page `/app/us/usc/t16/s45f` and its anchored form
   `…/s45f/c/5`, the version timeline and the chapter table of contents. For each stop, the share of
   the focused element's box covered by a `position: sticky` or `fixed` element it is not inside,
   and whether the element draws an outline or box shadow.

### Findings

| ID | WCAG | Finding | Where | Measured |
| --- | --- | --- | --- | --- |
| F1 | 2.4.11 (2.2 AA) | Moving backward with Shift+Tab, the focused element scrolls into view under the sticky chrome and is fully hidden. Forward Tab is unaffected. | Section pages; title and chapter tables of contents | `/app/us/usc/t16/s45f`: 42 of 249 stops fully hidden at 1280, 98 at 700, 8 at 375. `/app/us/usc/t16/ch1`: 55 at 1280, 76 at 700, 0 at 375 |
| F2 | 2.5.8 (2.2 AA) | Targets under 24 × 24 px with neighbours closer than 24 px. | The section contents list (`.contents__link`, 22.9 px rows); the 404 page's list of site sections (17 px rows) | 6 nodes per section page, 6 on `/app/404`, 5 on `/app/design`; 7 routes |
| F3 | 2.1.1 (2.1 A) | Horizontally scrollable tables with nothing focusable inside them. Already listed in `known-violations.json` (A4). | `/app/docs` parameter tables; the source-XML pane on `/app/diff` | 68 nodes on `/app/docs` |
| F4 | 3.1.1 (2.1 A) | `<html>` without `lang` on `/docs` and `/redoc`, from `get_swagger_ui_html` / `get_redoc_html` in `main.py`. Already listed (A4). | `/docs`, `/redoc` | from `docs/verification/a11y.json` |
| F5 | 1.4.3, 4.1.2 (2.1 AA) | Vendored Swagger UI and ReDoc: contrast, nested interactive controls, an unnamed `<select>`. Already listed (A10). | `/docs`, `/redoc` | from `docs/verification/a11y.json` |
| F6 | best practice | A statute's subsection headings are `<h3>` directly under the page's `<h1>`. | Section pages | 4 nodes per section page |
| F7 | best practice | Tables in the guide with an empty `<th>`. | `/app/guide/02-reading` | 4 tables |
| F8 | best practice | Duplicate landmark names and two `banner` landmarks, from rendering several copies of the chrome as specimens. | `/app/design` only | 4 landmarks |

No focused element lacked a visible indicator at any width. No other WCAG 2.2 AA rule fired.
Applying `html { scroll-padding-top: calc(var(--sticky-h) + 0.5rem) }` locally took F1 to 0 fully
and 0 partly hidden stops on both routes at all three widths.

### Not measured

- Any screen reader, voice control, magnifier or touch device (task A9).
- The WCAG 2.2 criteria axe has no rule for: 2.4.11 beyond the routes above, 2.5.7 Dragging
  Movements (no drag interaction found in `frontend/src`), 3.2.6 Consistent Help, 3.3.7 Redundant
  Entry and 3.3.8 Accessible Authentication. The sign-in and sign-up forms set
  `autocomplete="email"` and `current-password` / `new-password` and do not block paste; accounts
  are off in the UI (ADR-0034).
- The search-results routes, and the deployed site.

## Plan

Ordered by what each item closes. Each item names the check that shows it is done. A11, A12,
A13, A14, A15 and the code half of A4 landed in PR #128 (ADR-0111). A9's protocol, A10's statement at `/app/accessibility`, a text-spacing test (WCAG 1.4.12) and axe's label-in-name rule (2.5.3) landed in the PR after it; A9's first recorded run is still owed.

| Task | Work | Done when |
| --- | --- | --- |
| **A11** — WCAG 2.2 in the ratchet | Add `wcag22aa` to `axeTags` in `docs/a11y/routes.json`. Record F2 in `known-violations.json` under A12 for the length of A12 only. | `make test-a11y` runs `target-size`; `docs/verification/a11y.json` lists `wcag22aa` |
| **A12** — target size (F2) | Give `.contents__link` and the 404 section list a 24 px minimum block size or 24 px of spacing between rows. | `target-size` has no entry in `a11y.json` or `known-violations.json` |
| **A13** — focus not obscured (F1) | `scroll-padding-top` on `html` from `--sticky-h`, the token `scroll-margin-top` already spends. Add a Playwright assertion that Shift+Tab from the footer leaves no focused element fully under `.topbar` or `.sectionbar` at 375, 700 and 1280 on `/app/us/usc/t16/s45f` and `/app/us/usc/t16/ch1`. | The assertion passes in `make test-e2e` |
| **A4** (open) | F3 and F4: make each `.table-scroll` a focusable named region (`tabindex="0"`, `role="region"`, `aria-label`), as ADR-0054 did for statute tables; set `lang="en"` on the two shells in `main.py`. Remaining A4 scope: landmarks and heading order, including F6 (statute headings one level below the section's heading). | `scrollable-region-focusable` and `html-has-lang` leave `known-violations.json` |
| **A14** — best-practice tidy | F7: give the guide's empty header cells text or make them `<td>`. F8: wrap each chrome specimen on `/app/design` so its landmarks are not exposed, or name them uniquely. | `best-practice` scan of `/app/guide/02-reading` and `/app/design` is clean |
| **A9** — assistive-technology protocol (protocol written; no run recorded) | Write `docs/a11y/manual-protocol.md` on VA's matrix: VoiceOver + Safari (macOS), JAWS + Chrome and NVDA + Edge (Windows) as required; VoiceOver + Safari (iOS) and TalkBack + Chrome (Android) on real devices; macOS Voice Control for 2.5.3 label-in-name; 400% magnification. Five tasks per pass: open a citation from the search box, read a section and its notes, switch release point, compare two versions, copy a citation. Record each run in `docs/a11y/manual-YYYY-MM-DD.md`. | One recorded run with every required pairing |
| **A10** — conformance statement (published, "partially conformant") | Publish `/app/accessibility`: standard claimed (WCAG 2.2 AA once A11–A13 and A4 land), date and method of the last automated and manual audits, the route matrix, F5 as a dated exception for the vendored bundles, and a contact for reporting a barrier. Link it from the footer; add it to `routes.json`; cover it in the guide. | Route in the scan matrix; guide ratchet green |
| **A15** — gate becomes literal | When `known-violations.json` holds only the vendored-bundle entries, remove `waiveSeverity` from every reader entry, as WORKSTREAM-A standing decision 1 intends. | No reader route carries `waiveSeverity` |

After A11–A13, A4 and A14 land, the reader's own markup has no known WCAG 2.2 AA failure. After A9
and A10, the testing and the published statement match the VA practice in the table above. The
vendored Swagger UI and ReDoc stay a published exception; `/app/docs` is the reader's own API
reference and passes on its own once A4 lands.

## Re-running the audit

```
make ci-data                      # needs Postgres on :5432 (docker compose up -d db)
uv run python -m uvicorn main:app --port 8000 &
cd frontend && API_BASE_URL=http://127.0.0.1:8000 npx astro dev --port 4321 &
```

Then run axe with the tag list above against `http://localhost:4321`, or, once A11 lands,
`make test-a11y` against `make dev-all`.
