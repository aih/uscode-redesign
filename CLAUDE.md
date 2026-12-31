# CLAUDE.md — uscode-redesign

Versioned US Code retrieval site: any provision, at any release point (RP), via a URL scheme
mirroring the USLM `@identifier`. FastAPI + Postgres v1, XCiteDB later behind a repository
interface. Full context in [PLAN.md](PLAN.md); decisions in `docs/adr/`.

**Status:** The reader/API separation is live (`frontend/` exists, Jinja is gone). The release-point
inventory is seeded (382 RPs with real `currency_date` and a true global `seq`) and **the whole corpus
is loaded — 3,153 title-releases across 58 titles and 381 release points, 65,938 distinct sections,
5,466,652 (section, release) pairs stored as 489,738 `section_versions`, 91.0% deduped, 96,185,732
`guid_map` rows, 27 GB on disk** (ADR-0007's dedupe working at full scale); `structure_nodes` holds the
hierarchy from a streaming TOC pass (ADR-0006). The backfill is **COMPLETE** — the ledger is 3,153 `ok`
/ 44 `unavailable` / 0 pending, 9.7 GB on disk — and the S3 mirror (ADR-0013) holds all of it, verified
against the local corpus.

`storage/` has the `Repository` protocol + Postgres implementation, plus a second, narrower
`AccountsRepository`/`PostgresAccounts` pair for users/sessions/watchlists (ADR-0017 — not bolted onto
`Repository`, which stays version-resolution-only), and `storage/search.py` over OpenSearch (ADR-0028).
`api/` serves PLAN §4's routes — identifier lookup with `?release`/`?date`/`?format`, `?id=` guid lookup,
TOC, neighbors, versions (each entry carrying ADR-0074's change annotations and law attributions),
releases, a diff between two release points (ADR-0016), the batched
`/api/v1/labels` (100 identifiers max, the bound the route enforces), `/api/v1/search`,
`/api/v1/citation`, `/api/v1/status` (how current the mirror is and when it last checked, ADR-0036),
and auth + watchlist CRUD (ADR-0017). `frontend/` is the reader — **Astro 5 +
TypeScript + USWDS** at `/app/us/usc/…` (ADR-0011, ADR-0015), server-rendered with a handful of small
islands: sticky reading chrome, a version timeline, a reading-text redline (ADR-0026), keyword search,
hover previews (ADR-0024), one search-and-citation box (ADR-0023), a theme toggle (ADR-0027), and a copy
control (ADR-0033). Every response carries a cache policy (ADR-0018); every expensive unauthenticated
route is rate-limited (ADR-0029); CSP and frame headers are ADR-0030; accounts and bulk downloads are
built-and-off in the UI, a UI switch and not a security control (ADR-0034).

There is a **user guide at `/app/guide`** (ADR-0038) — eleven markdown chapters in
`frontend/src/pages/guide/`, rendered by Astro against `GuideLayout`. It is *executable*: each
behavioural claim carries a ` ```scenario ` block that is at once the documented walkthrough, a
Playwright test, and (when flagged `demo: true`) a captioned scene of `make demo-video`. A Vitest
ratchet refuses a reader route or an ADR that no chapter accounts for. See Documentation duties 6.

**Accessibility is a ratchet in the browser suite** (ADR-0039). `frontend/tests/e2e/a11y.spec.ts`
runs axe-core over the route matrix in `docs/a11y/routes.json` — 44 route entries (one expanding to
every guide chapter on disk), three viewports, both themes, one `forced-colors: active` pass and
eighteen interactive states — among them the compact reading density (ADR-0054), the open shortcut dialog
(ADR-0055), the open release switcher (ADR-0056) and both site menus open at a phone width
(ADR-0058), both navbar dropdowns (ADR-0061), the command palette (ADR-0062), the open
classification lookup (ADR-0067), the Sources view's card and keys (ADR-0103) and an open footnote (ADR-0113) — **396 scans**,
against `wcag2a`/`wcag2aa`/`wcag21a`/`wcag21aa`/`wcag22aa` (ADR-0111). A
violation whose (route, rule) pair is not in `docs/a11y/known-violations.json` fails the build, and a
serious or critical one fails **even when listed** unless its entry names that exact impact in
`waiveSeverity`. A route may declare **`readyWhen`**, a selector the scan waits for before running
axe: the two vendored bundles draw themselves, `load` fires on a shell, and a scan that lost that
race reported **one** node (`html-has-lang`, off the server's own `<html>`) where a rendered one
reports 174 — which is the whole of why this artifact's node count used to differ between runs of
identical code. Every entry carries the task that owns the fix; the measured baseline is
`docs/verification/a11y.json`. `make shots` carries the same ratchet for horizontal overflow at 320
CSS px and at 1280 zoomed to 200% (WCAG 1.4.10 and 1.4.4). Playwright's `globalSetup`/`globalTeardown`
for this live in `frontend/scripts/`, not `tests/e2e/` — **a global hook inside `testDir` is loaded as
part of the config, and every spec under it then collects as zero tests.**

**The inline/block partition in `uslm.ts` is measured, not remembered** (ADR-0040).
`scripts/inline_elements.py` counts how often each USLM element sits beside a non-whitespace text
node across the committed samples → `docs/verification/inline-elements.json`, and
`tests/uslm.test.ts` walks that artifact asserting nothing it found in prose renders as a `<div>`.
Elements the source uses **both** ways — `note` (30,981 block / 883 inline), `quotedContent` (875 /
2,701) — are in `CONTEXTUAL_TAGS` and decided per occurrence by `inRunningProse(el)`, marked
`.uslm-inlined`. `term` and `quote` do not exist in either schema's samples. The same test runs in
`collectBlocks`, so the redline does not split a sentence at a footnote marker.

**Contrast is computed from the tokens, in both themes** (ADR-0042). `uv run python
scripts/contrast.py` reads the token block out of `site.scss` and writes
`docs/verification/contrast.json` — 18 pairs, 36 checks — exiting non-zero on a failure. It and the
axe scan miss opposite things: the scan cannot see a pair no scanned route renders (**no route carried
a status badge**, so none was ever measured, and dark's was 2.25:1), and a token audit cannot see a
colour that is not a token (**USWDS's `.usa-nav__link` was 2.5:1 on every reader page** below 64em).
`--rule` is split: **`--edge`** bounds controls and is held to 3:1; `--rule` stays decorative and is
reported without a requirement. The list of pairs now lives in
`frontend/src/data/color-pairs.json`, which `/app/design` reads as well (ADR-0053). Two traps, both
hit here: **`.usa-alert`'s background is on
`__body`** (same shape as ADR-0027's footer note), and **a token used for a role it was not defined
for** — `.endpoint__method` took its *text* colour from `--panel`, which inverts, over a fixed
background.

**One navigation chrome, and the release point is a fact rather than an inference** (ADR-0043,
ADR-0044). `docs/ia-map.md` is the map — every reader route, derived from the guide ratchet's own
`readerRoutes()`, with each inbound link recorded as file:line — and it found that **only
`us/usc/[...identifier].astro` passed `crumbs`/`release`/`bar` to `Base`**, so `/app/versions` and
`/app/diff` carried no trail at all. Now: the breadcrumb ends at the provision on screen
(`aria-current="page"`), `SectionBar`'s steps name the neighbour from 40em up, and `ChapterRail`
lists the parent subdivision's sections in reading order with status badges **in place**, so a
repealed neighbour is visible before it is clicked (gotcha 9) — at the cost of the fourth API call
Day 6b dropped, and of showing `structure_nodes`' unversioned view, which the rail says out loud.
`ReleaseContext` replaces `Provenance` and adds what it never stated — **whether this is the newest
release point**; `ReleasePicker` is two GET forms (newest / a date / a named release point, two
because `?release=` beats `?date=` in `resolve_release`) posting to the **requested** identifier,
since building the action from `section.identifier` **dropped the provision anchor** on every switch.
The switcher **left the sticky stack** on a measurement: 19px of headroom under `--sticky-h` at
700px against a date field costing ~80, in the band `docs/backlog.md` already flags for 19rem of
chrome — 89px after the move, asserted in `sticky.spec.ts`. **ADR-0056 puts it back** as a
`<details>`, which answers that measurement rather than overruling it. Two traps: **`Astro.slots.has(name)` is
true for a slot whose content sits behind a false condition**, and **the first non-link text in the
breadcrumb bar inherits USWDS's own ink** (`$theme-breadcrumb-background-color`, light-page
assumption) and failed contrast in dark on every reader page — ADR-0042's `.usa-nav__link` again.

**The hover preview is keyboard-reachable and fails out loud** (ADR-0041, amending ADR-0024's
decision 4). The card no longer carries `aria-hidden="true"` next to `tabindex="0"` — focusable and
hidden from assistive technology at once, which is what ADR-0039's open-state scan found. It is a
`role="dialog"` with a per-reference `aria-label`; **Tab from the trigger moves into it, Escape closes
it and returns focus to the reference without scrolling**, and a dismissal *latches* — otherwise the
focus restore fires `focusin` on the trigger and the card the reader just closed reopens 300 ms later.
A fetch failure renders "Preview unavailable" plus the citation instead of nothing, and a 429 says so
by name; an `AbortError` stays silent, because that is the island superseding its own request.

**The brand is token overrides on USWDS and nothing else** (ADR-0052). Statutory text is **Spectral**,
the interface **Archivo**, monospace the system stack; both faces are Latin-subset WOFF2 in
`frontend/public/fonts`, built by `scripts/fonts.py` from pinned `google/fonts` commits into
`docs/verification/fonts.json` — **six files, 125,720 bytes, 45,872 of it preloaded**, and the build is
byte-reproducible only because the instancer is told to stop stamping the clock into `head.modified`.
The `@font-face` rules are hand-written: USWDS emits one per static weight, which **cannot express a
variable face**, and hard-codes `font-display: fallback`. Cap heights (**343 Archivo, 330 Spectral**)
are read out of the binaries, since USWDS normalises its type scale against them — the unit is cap
height in px at 500px, recovered from the two faces USWDS ships whose declared values match their
files. The palette is indigo `#31509d`, `#90302e` for repeal and error, `--version` `#036639` for
version semantics **and nothing else**, amber for the provision you asked for; `contrast.json` is now
**20 pairs, 40 checks, 0 failures**. Two traps: **USWDS's colour functions take a token name, not a
hex** — `get-color-token-from-bg` hands its result to `color()`, which fails the compile — so the
neutrals are `gray-warm` tokens and only the hues are the proposal's; and **`opacity` on text is a
contrast ratio no token can state** (`.soon__tag` at 0.85 over `--muted` was 4.4:1, invisible to
`contrast.py` and caught by axe). `--measure` replaces the `46rem` written out in five rules: **42rem,
a median 68 characters**, measured by `frontend/scripts/measure.mjs` (`make measure`) rather than
estimated. The face swap alone left line length identical and made pages
slightly **shorter** (§45f at 1280px: Georgia 8,829px → Spectral 8,798px); the narrower column is
what costs the scroll, **8,798 → 9,117, +3.6%**. The focus ring is still USWDS blue: the brand
assigns it the indigo, and `$theme-focus-color` is one compile-time value while the theme is chosen at
runtime.

**The design system has a page, and the page is the regression surface** (ADR-0053). `/app/design`
renders every part the reader is built from — the two faces and their roles, the reading measure,
the palette, the focus ring, the status badges, the breadcrumb and rail, the timeline, the redline,
the copy control, a search result row, and the four messages the site shows when it cannot answer.
Every specimen is the **component**, given specimen data, or the output of the library function that
builds that markup elsewhere; four blocks that were inline in a page became components to make that
true (`Timeline`, `SearchResult`, `NoResults`, `CitationNotFound`). It **reaches no data** — no API
call, no release point — so it renders the same on an empty machine as on the deployed box, which is
what lets `make shots` and the axe matrix treat it as a fixed target; the specimen provision is
under **title 0**, which OLRC does not publish, so its citations resolve to nothing. The contrast
table **computes itself in the browser** from the tokens the page resolved, so it is right in either
theme and reports the colour *in force* rather than the colour declared; the pair list moved to
`frontend/src/data/color-pairs.json` because `frontend/Dockerfile`'s build context is `./frontend`
and nothing under `docs/` exists at image-build time, and `tests/e2e/design.spec.ts` compares every
pair against `contrast.json`. Two defects it rendered into view, both components that were right in
exactly one place: an **unrecognised `@status` fell through to USWDS's `.usa-tag`** — a filled badge
in a colour the palette does not name and `contrast.json` never measured — and
**`.usa-breadcrumb`'s transparent background was scoped to `.contextbar`**, so outside the sticky
chrome the dark trail came back as a white slab; and **`Neighbors` dropped the space between a
section's number and its heading** — `§ 45eViolations of park regulations` on every section page,
because alone inside an element the text node between two expressions does not survive the Astro
compiler. **`WatchButton` is the one component the page does not cover**: accounts are off so it
renders nowhere, and its island calls `/auth/me` on mount, which the page's no-data property and
the test enforcing it will not have.

**The statute is set to a spec, and the spec is measured** (ADR-0054). **The subsection ladder did
not exist**: `--indent-step` reached only the *source's* `indentN` classes, so `(a)`, `(1)` and
`(A)` sat flush at one left edge on every section page. `uslm.ts` now marks every level below the
section root `prov` from its own `LEVEL_TAGS` — the stylesheet names no USLM element — and `.prov`
spends one step of `padding-left` per rung with the `<num>` hanging back into it. **One scale means
the structural one wins on a level**: `.prov` zeroes the source's `margin-left`/`text-indent`, which
were composing with it (§ 45f's subsections started 78px in, and two siblings at one depth sat 25px
apart because the source wrote `indent1` on one and `indent0` on the other). The step is **`1.5em`,
`1em` below 40em** — `em` and not `ch`, because **`.uslm-num` is bold and 3ch of Spectral Bold is
3px wider than 3ch of Spectral**, so every designator hung 3px into the column above. `scripts/ladder.py`
measures what it has to hold into `docs/verification/ladder.json`: **depth 7 at `/us/usc/t16/s1391`,
11 of 11,512 sections, 91.8% within depth 3, median designator 3 characters and 8 at worst**. Inside
the column, **the law is Spectral and everything written about the law is Archivo** — notes, source
credit and tables move to the interface face, and quoted amending text is a `<blockquote>` on a
labelled panel that keeps the reading face, because it is statutory text sitting inside a note that
is not. Tables arrive in a keyboard-reachable region named from their `<caption>`, **766 of which
USLM 2.x writes and which fell through to the `<div>` fallback** — invalid inside a `<table>`, so
the browser hoisted each one out. **`--measure` is `calc(38 * var(--reading-size))`** so the
character count rather than the width is held constant: **median 67, p10–p90 62–71, in both
densities** (`make measure`, which now exits non-zero outside 62–70). The **reading-density control**
(comfortable / compact) is `<html data-density>` stamped by the theme's own pre-paint bootstrap;
**0px of `--sticky-h` at 700/1024/1280** and 56px of header on a phone, where the header is not
sticky. **Print** drops the chrome, keeps the release facts, forces the notes open, and repeats a
running header carrying the citation and the release point; every `<ref>` prints `data-print-url` —
the citation URL, not the reader's `/app` path.

**Inside a section there is now somewhere to go, and one keyboard map for the site** (ADR-0055).
The ladder had reached the reading column and not the hover card, where ADR-0054's global
`.firstIndent-N` still pulled a first line two steps left with no padding to spend — so `(a)`,
`(b)` and `(c)` rendered **outside the card's padding box on `/us/usc/t16/s1391` and its
`overflow-y: auto` clipped them**, invisible, every line under them short its first character. The
ladder selectors are shared with `.cite-preview__body` and the card sets its **own
`--indent-step: 1em`**; halving the variable halves `firstIndent-N` too, which the
`[class*="indent"]` override it replaces could not do. Above the text, `SectionContents` renders
**`uslm.outline()`** — top-level provisions with their headings, then the source credit and the
notes. Provisions need no new anchor (`@identifier` is already their `id`); the apparatus does, so
**`RenderOptions.anchors` is opt-in and used once per document** — the section, a further
occurrence under one identifier (ADR-0021) and the hover card all render this markup into one page
and only the first may claim `#section-source`/`#section-notes`. The **section bar's number links
to `#main`**, because nothing new may be pinned: `--sticky-h` is what `scroll-margin-top` spends.
`KeyboardNav` moved into `Base` and binds `t b c [ ] s n / ?` on top of `←/j →/k u`, all of it from
**`lib/shortcuts.ts`**, which the dialog renders, `/app/design` renders as a panel, and the island
receives as JSON — an `is:inline` script imports nothing, so a binding written in the script would
be a second copy of the printed one. The help is a modal `<dialog>`. Two costs: **every route pays
3,678 more bytes of inline script** (`/app/` 9,000 → 13,000, `/app/us/usc` 34,500 → 37,500), which
is why that island's rationale is in its frontmatter docstring — written beside the code it was
6,500 a route; and **`j` is previous and `k` is next**, the reverse of the convention, now printed
on every page rather than in one sentence, left as ADR-0038's guide and `guide.spec.ts` already
have it.

**The release switcher is back in the sticky bar, as a disclosure** (ADR-0056, amending ADR-0044).
ADR-0044 had put the controls in the page body on a measurement — 19px of headroom under
`--sticky-h` at 700px against a date field costing ~80 — and the cost was the release point written
twice on every section page and ~180px of controls above the statute whether or not the reader
meant to move in time. `ReleasePicker` is now a `<details>` in `.contextbar` whose **closed summary
is the line the bar already carried**, so the stack is the height it was, and whose panel is
`position: absolute`, so opening it moves nothing — asserted at 700px and 1280px in
`sticky.spec.ts`, which measures `.contextbar`'s box open against closed. Native `<details>`, so it
costs no script and the two GET forms are unchanged. Two traps: **USWDS gives `.usa-button`
`width: 100%` below 480px**, which at 320px took the whole row and squeezed the release menu beside
it to nothing; and below 30em `.topbar` is `display: contents`, so a panel positioned against
anything but `.rpswitch` itself has no containing block short of the viewport and `top: 100%` puts
it a screen height down the document. `b` joins the keyboard map — the `<footer>` with
`block: "end"`, the counterpart to `t`'s `#main` — and the scenario vocabulary gains
`expect: { inViewport: true }`, since `visible` is true of an element a screen below the fold.
**The guide's chapter list is pinned and scrolls on its own**, the ADR-0050 arrangement, at an
offset of its own: `--sticky-h` is a scroll-margin budget rounded up over the tallest chrome a
*section* page carries, and a guide page's sticky chrome **measures 124px** at 1024/1280/1440
(`.topbar` alone), so honouring 19rem as a `top` offset started the list 180px below the bar — the
reason the rule there had read "not sticky, deliberately".

**The site menus collapse into a hamburger below 64em** (ADR-0058, amending ADR-0011). `SiteHeader`
argued the other way — "a menu you must tap to see is worse than four links you can already read" —
when there were four links; there are seven, and nine in the footer, and measured on
`/us/usc/t16/s45f` that was **416px of header and 326px of footer nav at 375px** on an 812px screen.
Both are now a native `<details>`, the disclosure ADR-0056 chose for the release switcher, so it
still costs no script and `<summary>` carries its own expanded state. The header's panel is
`position: absolute` — the header is sticky between 40em and 64em, so a panel in flow would be
`--sticky-h` growing while it is open — and the footer's is in flow, since nothing down there is
pinned; the disclaimer stays outside the disclosure. From 64em up the summary is hidden and
**`::details-content` is forced visible**, which is the only way to reach a closed `<details>`'s
content, with an `@supports not selector(::details-content)` fallback that leaves the hamburger
rather than leaving the nav unreachable. **`--sticky-h` drops 25rem → 23rem** in the 40em band
(sticky stack 393 → 241px at 640, 337 → 241 at 700; header 416 → 232 at 375, 216 → 120 at 700).
Three traps: **USWDS's `*, ::before, ::after { box-sizing: inherit }` matches no pseudo-element**, so
`::details-content` broke the chain, every link inherited `content-box`, and USWDS's `height: 100%`
on `.usa-nav__link` made that **28px of extra desktop header** — at widths that never see the
hamburger; **USWDS's small-width `.usa-nav` is a centred flex *column***, so overriding it with
`display: flex` alone stacked the chrome and read `.navtools`' 16rem `flex-basis` as a height; and
**a flex line breaks on the sum of its items' hypothetical sizes, before any of them shrinks**, so
the search box's 14rem of basis wrapped the chrome's row from 640 to 690 and left 1px of slack at
700 — passing here and failing in CI, where the scrollbar is 15px of the viewport. `flex-basis:
0` in the band removes the search box from the wrap calculation entirely — only the `flex: none`
controls count — and `flex-grow` still hands the box everything left over (ADR-0058's addendum).
**The row still did not fit, and what wrapped was inside the search box rather than the row**
(ADR-0059): at 640 the box got 166px against the 164px its own label needs, so in CI "Search or go
to a citation" ran to a second line and the header grew 11.5px — the density control costing
`--sticky-h` after all. The two toggles now **keep their icons and drop their words below 64em**,
which returns ~130px (box 166 → 302 at 640, header 232 → 176 at 375), and their accessible names
were already written by their own islands. Two traps: **`.density-toggle__label`'s base
`display: inline-block` is later in `site.scss` than the 40–64em rules**, and a media query adds no
specificity, so the override has to sit beside it; and **a layout with 2px of slack passes on macOS
and fails on Linux** — `.authnav` is 149px here and 154 there. The
same session: a search result leads with its citation (`resultCitation` in `lib/cite.ts` — `16
U.S.C. § 3831`, or `Title 16, CHAPTER 1—` for a structural node), and the redline's top line is the
result alone — `No changes`, or `2 lines added` — with the `sourceDelta` prose replaced by one line
under it linking the source redline, and shown only when the stored XML actually differs.

**The Source and Notes disclosures toggle, and look like they do** (ADR-0060). They could not: the
rule forcing `.uslm-details::details-content` visible from 40em up wins over the element's own state,
so on every desktop reader the summary flipped `open` and **changed nothing on screen** — and there
was no caret either, since a `<summary>` draws its marker on a `display: list-item` box and this one
is `display: flex` for the touch target. The summary is now a chip on `.rpswitch__summary`'s terms —
box, `▾`/`▴`, hover fill, focus ring — and `ApparatusDisclosure.astro` sets `open` at 40em and up,
stamps `data-apparatus="live"` and thereby retires the override, which is now
`html:not([data-apparatus="live"])`: CSS cannot default a `<details>` open by viewport, because the
open state is an attribute and one cached document is served to every width. Both paints show the
same thing, so nothing flashes, and scripting-off keeps the old behaviour. `c`, `n` and a fragment
jump open what they land on. **A card's fragment arrives after that script has run**, so
`CitePreview` opens the disclosures it injects — without it a preview of a repealed section (often
nothing but apparatus) was a shut box whose first focusable sat inside `content-visibility: hidden`,
where `.focus()` silently does nothing and ADR-0041's Tab-into-the-card stopped dead.

**Below 64em the header is a bar and a search row** (ADR-0064). `.navbar` is 52px — Menu, the site's
name, the light/dark switch — and `display: contents` from 64em up, where its three children are
items of the row ADR-0061 built, so the desktop header is untouched. The one search box has a
full-width row under the bar and is on screen without opening anything, which **retires ADR-0058's
`flex-basis` addendum and the two band-scoped bases it left**: those were about a row the box
*shared*. **More is not a disclosure there** — its summary is `display: none` and its
`::details-content` forced visible, `.navmenu`'s desktop arrangement run the other way round — so the
sheet reads Titles, My Provisions, REFERENCE, HELP, DISPLAY, Accounts, the group labels serving as
the dividers. **The wordmark is written twice**, one copy displayed per band: it must precede the
menu at desktop and follow it on the bar, so no single DOM gives both bands a tab order matching the
reading order, and `order` on a flex item is what ADR-0061 decision 4 refused. `display: contents` on
the `<nav>` would have reached the same layout and was rejected because **whether a boxless landmark
survives in the platform accessibility tree is not checkable here** — `page.accessibility` is gone
from Playwright and axe computes landmarks from the DOM. `ThemeToggle` renders twice and **ships its
script once, from the later instance**, binding every `[data-theme-toggle]`; the theme is therefore
reachable twice below 64em, which is what the spec asks and what ADR-0064 records as its cost.
Header **148 → 104px at 320**, unchanged at 375–1023, bar 52px, sticky stack back to ADR-0061's
**225px** (`make mobilebar` → `docs/verification/mobilebar.json`) after the first draft's half-rem
paddings measured 233 and `sticky.spec.ts`'s 60px of headroom refused it. Two traps: **`.navdrop__summary`'s
`width: 100%` plus 2rem of side padding was 32px wider than the sheet holding it** — ADR-0061's
`content-box` `<summary>` in a horizontal form — which drew the Titles caret past the right edge of a
panel that clips, invisible on every narrow window; and `:root[data-theme="dark"] a` at 0-2-1 took
the bar's wordmark blue, the third component to need the three-class count.

**A dead end says where else to go** (ADR-0065). A 404 offered the front page and nothing else; it
now offers the nearest identifier above the failed one that resolves, with the trail to it —
`ancestorIdentifiers()` walks up and stops at the title, and nothing is offered when nothing above
resolves either. An identifier absent at a release point without being repealed (gotcha 3) reads
like a typo, so when `/versions` knows it the page says at how many release points it *is* in the
Code and from which to which. The appendix explanation moved from one surface to both: `5 U.S.C.
App. 3` parses to `/us/usc/t5a/s3` and OLRC publishes nothing there, and `_appendix_hint()` is now
named from the identifier so `/api/v1/citation` and the identifier lookup give one answer, naming
**both** real forms. And a shed `/app/diff/` was `text/plain` with no chrome — a navigation is now
rewritten to `/app/429` **at the URL it asked for**, while a fetch still gets the text body
`CitePreview` reads by status. **No search box on the error page**: there is one on this site and it
is in the chrome at every width, and a second would duplicate the `site-q` id `/` reaches by. The
**redirects table gotcha 3 suggests is declined** — OLRC publishes no machine-readable map from a
vanished identifier to where its subject matter went, and one populated by guessing would send a
reader silently to the wrong provision. **An address that is no page at all gets the reintroductions-us
404** (ADR-0099): the page names it, 301s a letter-case or trailing-slash variant of a page,
offers up to three near misses (the path read as a citation when a segment is `t16`, then pages
within 0.8 similarity from `lib/notfound.ts`'s `STATIC_PAGES`, which `tests/notfound.test.ts` holds
equal to `src/pages`), a lookup link to `/app/goto` and the sections of the site; a browser's 404
outside `/app` and `/api` is a 302 to the same path under `/app`.

**Comparing is one click, and the API stopped diffing the guids** (ADR-0066). `CompareWith` is a
`<details>` on every section header: one named comparison plus a `<select>` of every older release
point, as a link and a GET form. The default is **not** the previous release point — the Code
republishes every title at every one, so that redline is usually empty — but the last release point
that held *different* text, read off the section's version timeline. **Not `content_first_seen`**,
which does not mean what it is called: § 45f's newest group reports `first_seen: 119-99` while its
own `releases` run from `117-80`, because the field follows the stored fragment's `first_release_id`
and an incremental load can attach an earlier release without lowering it. `?at=/c/5` rides through
both routes, `ReadingBlock` carries the `@identifier` of the nearest enclosing element, and the
redline **marks that run inside the whole section** with a line above saying how much of the change
is in it — including when the answer is none. The API diff drops `@id` by default (`?guids=keep`
restores ADR-0016's verbatim contract, tested by reassembling both sides byte for byte) and memoises
on the resolved pair when both are pinned: `make diffcost` → **§ 1536 4,063.9 ms → 1.8 ms, § 668dd
3,216.1 → 7.2, 399 ops → 3**, not a constant factor because diff-match-patch short-circuits on a
common prefix. Two consequences of making comparisons ordinary: the reader's diff limiter goes
**8/0.5s → 20/1s**, and the tests that empty that bucket moved to a Playwright project of their own
that runs last, because the bucket is global and every worker shares one address.

**The version-change data has a page, fed by a synced artifact** (ADR-0076,
`docs/version-data-page-spec.md`). `/app/data/version-changes` says how a transition between two
stored versions is classified and attributed, then shows what the corpus contains: the corpus-wide
totals, the four kinds with their shares, and all **56** titles that have change rows in four
orders. It **reaches no data** — the property ADR-0053 gave `/app/design` — so the axe matrix,
`make shots` and a guide scenario treat it as a fixed target on any corpus. The figures come from
`frontend/src/data/version-changes.json`, **a copy** of `docs/verification/version-changes.json`
made by `make sync-verification`: the reader image builds from `./frontend` and nothing under
`docs/` is in that context, so importing across the boundary gives a working dev server and an image
that does not build. `frontend/tests/versiondata.test.ts` fails on drift and asserts the
reconciliation — the 56 rows sum to all four kind counts, to `change_rows` and to `text_classified`.
The corpus is **58** titles; **11a and 28a hold no sections at any release point**, which is why the
table is 56 rows and why the page says so. Three shapes a naive renderer gets wrong, all in
`lib/versiondata.ts`: `by_kind` is sparse (**18a has no `text` key, 50a no `structure`**), a share is
`null` wherever its denominator is zero (`by_kind.initial.share`, 18a's `text_classified_share`) and
is rendered as a dash, and a title number is a string (gotcha 16). `SortBar`'s `activeKey` **read the
classification vocabulary by name** and gave every other value to `pl`; it now strips the `-desc`
suffix. A count column's forward direction is largest first, since `SortBar` sends an option that is
not in force to its own forward direction.

**The API caches payloads in Redis, invalidated by a corpus generation** (ADR-0078). One row,
`corpus_state`, is bumped by statement-level triggers on all fifteen corpus tables inside the
writer's own transaction (migration `a3f8c2d1e6b7`), so no writer can forget; every cache key is
`usc:g{G}:…`, and an ingest commit orphans the lot atomically with the data — the contract is
"visible to the next request", not a TTL. The generation is read **before** the data
(`Repository.corpus_generation()`, lazy so a 429 still costs no connection), and what is stored
is the **payload**, never the HTTP response, so ADR-0018's headers are computed fresh on every
hit. Cached: releases, titles, versions, the TOC, the labels batch; the diff memo is two-tier
(gen-keyed LRU + Redis) which also fixed a latent bug — nothing called `clear_diff_cache()` in
production, so a `--force` re-load could serve a stale pinned redline until a restart. Every
generation-reading response carries `X-Corpus-Generation`, and the reader's release memo
(ADR-0045) now keys on it instead of on five minutes — `frontend/src/lib/generation.ts` tracks
the max seen, monotonic. `REDIS_URL` unset = no cache, everything as before; a Redis error
starts a 30 s cooldown and the site computes; `/health` reports
`redis: disabled|ok|unavailable` without failing on it. The classification listings and the rate
limiters are deliberately not moved (the spec's R3; ADR-0029's per-process debt stands).
`docs/redis-caching-spec.md` on PR #70's branch is the investigation this implements.

**The reader is installable** (`docs/pwa-spec.md`, ADR-0079, ADR-0080, ADR-0081). The manifest is
`/app/manifest.webmanifest` — `id`/`scope` `"/app/"` with the trailing slash, `display: standalone`,
colours read from the token block — with five generated PNGs under `/app/icons` pinned by
`docs/verification/icons.json` (`scripts/icons.py`, the `scripts/fonts.py` pattern), one
`theme-color` meta kept on the resolved theme by the pre-paint bootstrap and `ThemeToggle`,
`viewport-fit=cover` paired with safe-area padding, and a standalone window treated as
`usc-linktarget === "same"` so cross references and search results stay in the app. Offline is
`frontend/public/sw.js`, hand-rolled: network-first with navigation preload for `/app` navigations,
storing only `ok` non-`redirected` responses (the last 40, `usc-pages-v1`), cache-first for
`_astro` and cache-first-with-background-revalidation for fonts/uswds/icons (stable names whose
bytes regenerate in place; the assets cache is bounded at 120 entries, the offline page exempt),
everything else passed through; a failed navigation falls back to the
cache and then to the self-contained `/app/offline`, which lists the cached sections and uses no
`Base` chrome. The install surface is **one hidden row in More › Help** (`InstallApp`): a button
revealed by `beforeinstallprompt` (stash → `prompt()` on click, hidden on `appinstalled`), a link
to the guide's install section on iOS Safari, nothing in a standalone window — enforced by the
script and by a `display-mode: standalone` media rule both. `tests/pwa.test.ts` holds the manifest
contract; `tests/e2e/pwa.spec.ts` proves offline in a browser; the iOS device pass is owed
(`docs/deploy-status.md`).

**A load that did not finish is not a load** (ADR-0082). A `title_versions` row is written at a
load's first commit and its completion marker `sections_loaded` last (ADR-0014); every query that
decides where a title is served from — `_served_from`, `_latest_release`, `list_releases`,
`list_titles` — now carries `_load_finished()`, so a row without the marker is inert. It was not:
on 2026-09-10 the box's loader was OOM-killed mid-way through title 42 at 119-102, and for six days
every page of title 42 was served from a release point holding none of it, under every alarm
reading OK. The kill was `load_release` selecting every `SectionVersion` row of the title to decide
what was new — **136,213 rows, 3.8 GB of XML, 5.48 GB peak** — where the loop reads two fields;
`known_versions_statement` selects four columns (**0.17 GB**, `scripts/load_memory.py` →
`docs/verification/load-memory.json`), and the whole title 42 load peaks at 303 MB.
`Repository.corpus_health()` reports `incomplete_loads` and `unloaded_titles` (measured from the
newest fully loaded release point, so the 44 never-published title-releases stay out of it);
`/api/v1/status` carries both and the reader's currency note says them first; `update-corpus.sh`
publishes `USCode/CorpusIncomplete` from an EXIT trap on every run and `uscode-corpus-incomplete`
alarms on it with missing data breaching.

**A section absent from a release point shows its last text, with a warning** (ADR-0083, amending
ADR-0065). A section can leave the Code without a `repealed` marker — renumbering, transfer, a
re-cut range (gotcha 3): **5,152 of 65,938 sections are absent from their title's newest loaded
release point** (title 10 1,139, title 14 406 — `/us/usc/t14/s1` ends at 115-384not282not334). A
request for one at a release point that lacks it used to 404; `get_section` now falls back to the
newest release point *before* it that publishes the section (`_last_release_holding`), sets
`SectionResult.absent_from`, and `served_note` says which release point lacks it, where the text is
from, and to check the most recent release point. The reader renders that as a warning alert with a
link to the title at the newest release point. Backward only: a release point before the section
existed is still ADR-0065's 404. `labels` does not fall back (a recorded cost).

**A section's history between two dates** (ADR-0084). `GET /sections/{id}/versions?from=&to=`
resolves each date the way `?date=` does and answers `window`: each end as it resolved (with the
section route's own `note` and the release point's `caveat`), `changed` from the two ends'
guid-stripped hashes, `change_kinds` for what arrived in between, the diff; `versions` is cut to
the window by `versions_in_window` in `storage/repository.py`, pure and shared. Every entry carries
`first_release`/`last_release` with dates. The windowed form shares the diff's rate limit through a
dependency that reads the query string; both routes memoise the redline on the *served-from* pair.
**The reader does not call that form** — it renders from one address for everyone against a
person's budget — so `/app/versions` cuts the window itself (`versionsInWindow`, the same walk in
TypeScript) from the plain timeline and two `?date=` section fetches, and diffs the reading texts,
under the diff's middleware bucket when `?from=` is present; `SectionOut` gained `content_hash` so
the verdict compares hashes rather than redlines. The form is `VersionWindowForm`, the answer
`VersionWindowResult`, both on `/app/design`; an empty `?from=`/`?to=` is stripped like an empty
`?release=`. On the one search box, **`history <citation>`** (short form `v`: `v 16/2201`, `v16/2201`) lands on the history and
`history <citation> from <date> to <date>` on the answer (`parseHistory` beside `parseCites`; the
citation still goes to `/api/v1/citation`); a title or chapter gets a message, not a redirect. Two
traps: the timeline's release labels carry no dates, so the reader needs `cachedReleases` to place
an end where the section does not exist; and `new Date().toISOString()` is UTC's calendar, which
is tomorrow in a US evening.

**The site says how current it is in the chrome** (ADR-0085). `Base` reads `/api/v1/status` once
per five minutes per process, or sooner when the corpus generation moves (`lib/sitecurrency.ts`,
null answers not kept), and hands the header a `Dateline` — *Current through 07/12/2026 · 119-102*
under both wordmarks, "release point" read aloud and not shown — and the footer a `FooterCurrency` with the day of the last
check (a date, since a pinned page is cached for a year) and the warning headline first when there
is one; the front page carries `SiteCurrencyPanel` above the example citation. **No header height
changed**: on the bar the dateline is absolutely positioned inside the home link's 44px box with
`pointer-events: none` (bar 52px, header 104px), below 30em "Current" is visually hidden too at
0.72rem and below 22.5em "through" as well, so `07/12/2026 · 119-102not101` fits the 162px a 320px
bar leaves the brand, and from 64em the logo's margins give back the line (73.52 → 73.47px) and
the line is 0.72rem so a 13-character label fits the 238px logo. The two parts are flex
items on a one-line clipping box, so a label too long for the bar drops out of sight and stays in
the accessibility tree. `/app/design` passes `currency={false}` and renders the three components as
specimens. Three traps: **a logo widened by its dateline overflows at 1280px and 200% zoom**, where
`make shots`' CSS `zoom` lays the desktop header out in 640 CSS px (237 → 272px put the search
button 10px past the edge), which is why "release point" is never shown; **text split
across flex items loses the spaces between them in `textContent`** (`ReleaseContext`'s line has the
same shape), so the separators carry their own; and **the development corpus's newest label is `119-102`,
CI's is `119-102not101`**, so a width check against the live label passed here and clipped there
— `currency.spec.ts` now substitutes the 13-character label itself. Search results now say where the **text** last
changed: `Repository.change_points(version_ids)` reads `section_version_changes` for a page of
results in two queries, and a row reads *text unchanged since 115-442 · XML/metadata changed at
118-274not159* when a notes-only or metadata-only change came later — ordered by the earliest
mapped release, so it no longer repeats the index's `first_release_label`, which ADR-0066 showed
can be later than the text's arrival.

`make test` = **1,494** Python tests; `make test-web` = **653** frontend tests; `make test-e2e` = **868**
Playwright tests, 397 of which are the accessibility scan (**all three are required** — reader
coverage lives in Vitest since Jinja retired), and
**CI runs all three on every push** (`.github/workflows/ci.yml`, Postgres service container, offline
fixtures via `make ci-data`, `USC_REQUIRE_INTEGRATION=1` so a misconfigured job can't go green having run
nothing).

**Session history lives in [BUILDLOG.md](BUILDLOG.md)** — one entry per session, and in `docs/adr/`
(139 ADRs, numbered to 0142 — there is no ADR-0048, and 0077 and 0127 are claimed on open branches). Read the entry you need rather than assuming; this file deliberately no longer restates them.

**Deployed** to one EC2 box at `uscode.linkedlegislation.org` (ADR-0020 + ADR-0035): images built by
Actions on arm64 and pushed to ECR, deploys by SSM, corpus seeded by `pg_restore` from the mirror.
**The source is polled daily and every poll is recorded** (ADR-0036): `python -m ingest check` writes a
`source_checks` row whether it succeeds or fails, runs the full load chain only when OLRC has published
something new, and `GET /api/v1/status` and `/app/releases` say when the site last looked — a mirror
that has stopped updating is otherwise indistinguishable from one with nothing to update. A weekly
`--force` sweep from Actions is the backstop. **The poll reads two pages** (ADR-0087): OLRC keeps the
*current* release point on `priorreleasepoints.htm` as a commented-out `<li>` and uncomments it only
once its successor supersedes it, so a poll of that page alone learns of a release point only after it
has stopped being current — the site sat at 119-103 against the source's 119-108, with every check
reporting OK. `fetch_entries` reads `download.shtml` as well: the label from the per-title XML zip
links, the date from the heading, the affected titles from the rows marked `usctitlechanged`. **On
2026-10-12 OLRC relaunched at new addresses** (ADR-0091): the poll reads `priorreleasepoints.html`
and `download.html`, the old `.htm`/`.shtml` addresses answer HTTP 200 with "Page Not Found", and the
prior page lists a window of recent release points (one, that day) instead of the history, so
`merge_inventory` appends what it lists to `release_points` rather than reseeding from it. A new
release point after a gap, or one with no changed titles marked, is planned in full. Release points
between 119-111 and 119-118 are no longer published and are not loaded. The classification poll
reads `classification/tables.html` and `priortables.html` (ADR-0093): Stat. pages link
`/images/stat/{v}/{p}.png` instead of `statviewer.htm`, and a prior table served as an empty
viewer with no `<pre>` is skipped with its stored rows kept. **Every source page is matched to a registered format before it is parsed** (ADR-0094,
`ingest/source_formats.py`, history in `docs/source-formats.md`): the prior page, the download
page, the classification index, a table and the ECCT, one `SourceFormat` per markup OLRC has
served, retired ones kept, each with a committed capture its signature is tested against. A page
matching none is a failed check naming the formats tried; the check rows record the ids
(`source_formats`). On 2026-10-23 the prior page was a `<li>` list again (`download/119-121.html`,
dates spelled out, back to 119-73not60), the download page's heading lost its date, and 117-2,
118-1 and 118-2 carried their rows as `var ctRecords = [...]` in the empty viewer's script. A
release point the site does not hold is inserted where the source lists it, so 119-117 lands
between 119-111 and 119-118 and every later `seq` moves up. **A release point can also be assembled section by section from the
classification tables** (ADR-0095, `ingest/section_update.py`): `python -m ingest sections-update`
takes each title's newest completed load as the base, looks up the laws the release point adds
(`law_in_window`) in the tables and the ECCT, fetches only the sections their rows name, and maps
every other section to its base version — `title_versions.load_method='sections'`,
`base_release_id`, and one `section_update_items` row per (section, law). A law no loaded table
covers stops it (exit 3). The title's file, when it loads, replaces the assembled load. The answer
says which kind a section is (`assembled_from`, `fetched_for`, `note`). Title 16 at
119-102not101 rebuilt from 119-99 by fetching §§ 2201 and 2206 matches its file on all 5,095
sections (`scripts/section_update_check.py`). `update-corpus.sh` runs it after `load-all`; the
source's per-section page (`/us/usc/t26/s501` → `/us/usc/119-134/t26/s501/`, captured 2026-10-27)
is HTML, so `USC_SECTION_URL` is unset and the sections come from a title zip. **The whole site is `Disallow: /` to crawlers**
(ADR-0037) — except the landing pages in `/sitemap.xml`, which Googlebot and Bingbot may fetch from their published address ranges (ADR-0098, `deploy/searchbot-ranges.sh`) — served from the Caddyfile, because `robots.txt` belongs to the host and one Caddy owns
it; blunt on purpose while the site is a demo, after two AI crawlers walking the `?release=` axis
(25M reader pages behind it) pinned the box at 43,068 requests/hour against ~48 human ones. A
Caddyfile change only reaches the running proxy because `deploy-on-box.sh` **force-recreates** it:
the file is a single-file bind mount, which binds an inode, so `caddy reload` would reload the
pre-`git checkout` file and exit 0. **The site went down for ten hours under six green alarms, and now something asks whether it
answers** (ADR-0073). Meta's `meta-externalagent` walked the `?release=` axis — 7,155 of 7,172
requests in an hour over ~60 addresses in `57.141.0.0/24`, having fetched `/robots.txt` 21 times in
24 hours and read `Disallow: /` — and the pages it asked for were never slow (0.3–1.0s). What made
it an outage is that **all fifteen pooled connections ended up `idle in transaction` on
`ClientRead`**: FastAPI closes a dependency's session after the response is sent, so a response that
is never sent is a session that is never closed, and Postgres holds that state forever — so it did
**not** recover when the load eased. Every alarm was a resource tripwire and the outage used no
resource (load average 0.73, 2.1% api CPU, 0.0% Postgres); the api container's own healthcheck had a
failing streak of **2,710** and a Docker healthcheck's only effect is a word in `docker ps`. Now:
declared crawlers get **403 at the proxy** (enforcement of ADR-0037's policy, not a new one — and
ADR-0029's per-caller limits would never have fired at two requests a minute per address);
`storage/session.py` sets `statement_timeout` 20s and `idle_in_transaction_session_timeout` 30s
**per transaction**, via an `after_begin` listener on a sessionmaker of storage's own, because
**ingest shares `db/base.py` in its own process and must stay unbounded** and because **applying the
bounds at session construction makes every early-rejected request need a database**
(`tests/test_rate_limit.py` caught that); the pool is 10+20 with `pool_pre_ping` and
`pool_timeout` **30s → 2s**, so it sheds rather than queues; uvicorn carries `--limit-concurrency 64`
and Caddy `dial_timeout`/`response_header_timeout` on both upstreams. **`deploy/watchdog.sh`** runs
every minute, probes both surfaces through the proxy, publishes `USCode/SiteUp` and restarts the HTTP
services after three failures — deploy lock first, ten-minute cooldown — and `uscode-site-down`
treats **missing data as breaching**, since a box too wedged to run cron publishes nothing.
**The reader is served only to a client that carries a cookie** (ADR-0088, 2026-09-19). A third
crawl, and the first that neither `robots.txt` nor ADR-0073's declared-crawler 403 can touch: one
hour of the proxy log is **15,307 requests from 11,835 distinct addresses** — 1.3 each, over 3,758
/16s — every one presenting a plausible Chrome User-Agent, 84% of them on the `?release=` axis. It
emptied the box's CPU credits, which is four hours of outage on 2026-09-19 and a failed watchdog
probe every hour or two after. Per-caller budgets cannot see a caller that sends 1.3 requests. What
they all share is that **0 of 14,400 `/app` requests carried a `Cookie`** and those 14,400 pages drew
**21** asset requests, so the proxy asks for one: `/app*` with no `usc_h` gets a 403 that sets the
cookie and reloads once, before Astro renders and calls the API four times. It is keyed on the
hostname — `USC_GATE_HOST`, default `gate.invalid` — so `make dev-all`, Playwright and `make shots`
never meet it, and **`deploy/watchdog.sh` sends the cookie**, or its probe of `/app` reads the gate as
an outage and recreates the containers every ten minutes for ever. `/api/v1` is **not** gated —
programmatic use is the point of the API — and carries a second kind of limit instead:
`global_rate_limit` in `params.py` is one bucket for **every caller outside the deployment at once**,
on the routes that pin a release point (`?release=`/`?date=`/`?id=`, burst 120, 6/s), with the
reader's own server-side calls exempt by address. Measured after the deploy: 318 of 351 requests
answered 403 at the proxy, api 3.19% → 0.95% CPU, frontend 1.76% → 0.02%. Not done, and recorded as
such: no address blocks (3,758 /16s), and nothing defends against a scraper that keeps cookies —
the next rung is a proof-of-work interstitial or a CDN challenge. One trap: **Python's `ipaddress`
counts the documentation ranges (`203.0.113.0/24` and friends) as private**, so they are not
stand-ins for an outside caller in a test.

**The root disk filled and took the way in with it** (ADR-0086, 2026-09-18): Docker's default
`json-file` driver keeps logs forever and nothing bounded them, so 7.36 GB of container logs —
**4.66 GB of it the statutes project's `edge-caddy`** — filled the 20 GB root volume, and a full
root filesystem *also* stops the SSM agent writing a Run Command script, so the outage and the loss
of remote access had one cause. Nothing alarmed because `uscode-disk-high` watched only
`/var/lib/uscode` and that metric had **never published a datapoint** — the CloudWatch agent was
configured by hand for memory alone, and `notBreaching` read the silence as health. Now: `50m × 3`
in `docker-compose.prod.yml` **and** in the box's `/etc/docker/daemon.json` (the daemon default is
what reaches another project's containers), `uscode-root-disk-high` on `/`, both disk alarms
`breaching`, the agent's config committed as `deploy/cloudwatch-agent.json`, and a 40 GB root. Three
traps: **a full disk cannot grow itself** — cloud-init dies on `ENOSPC` before its `growpart`
module, so a resize needs the volume attached elsewhere; **`ssm:StartSession` authorizes against the
instance *and* the session document**, and the denial names the account-owned ARN, not the
AWS-owned one; and **`/etc/fstab` named the data volume `/dev/nvme1n1`**, so reattaching the root
volume reordered the devices and mounted the *statutes* volume at `/var/lib/uscode` — the uscode
database started on the statutes cluster, two postmasters on one data directory, which
`postmaster.pid` missed because each container has its own PID namespace. `bootstrap-box.sh` now
writes the UUID and verifies the mount. A `docker restart` does **not** apply a new log cap; the
container must be recreated.

**A caller the site knows can carry a token** (ADR-0096). `Authorization: Bearer <token>`,
checked against `USC_API_TOKENS` (named SHA-256 digests with a `scale`, made by
`scripts/api_token.py`): the per-caller limiters key on `token:<name>` and multiply burst and
refill by the scale, the shared budget on pinned routes does not apply, and an unrecognised bearer
token is a `401`. Written for reintroductions-us, which checks every US Code section a bill cites.
Generating, storing on the box, using, rotating and revoking a token: `docs/api-tokens.md`.

**The edge's access log is in Grafana** (ADR-0097). The `alloy` service (compose profile
`observability`, started last and non-fatally by `deploy-on-box.sh`) reads `edge-caddy-1` over the
Docker socket, adds location and ASN from DB-IP's free databases (`deploy/geoip-update.sh` →
`$DATA_ROOT/geoip`), classifies network (`cloud`/`isp`/`education`/`government`/`unknown`), client
(`ai-crawler`/`search-engine`/`other-bot`/`script`/`browser`/…) and outcome, and sends one JSON line
per request over the api's OTLP credentials as `{service_name="edge-proxy"}`; the "Traffic
sources" dashboard (`deploy/grafana/traffic.json`) reads it with `| json`. `tests/alloy/run.sh`
(CI `edge-logs`) runs the config unchanged against a real Caddy.

**A source layer says which Act each passage of a section comes from** (ADR-0101). A section's
**text stream** is its text nodes in document order outside the source credit and the notes,
nothing normalized, counted in UTF-16 code units. The parser layer builds it (`text_stream`, with
the blocks and the `num`/`heading`/`footnote` parts; `apparatus` returns the credit and the notes by
paragraph) and so does the reader (`textStream` in `uslm.ts`); the two agree, and equal the text of
`render()`'s HTML outside its two `<details>`, on all 11,512 sections of the four samples
(`docs/verification/text-stream.json` for the fixtures on every push,
`text-stream-samples.json` for the whole samples in the slow job and a step of the web job). A
layer file is `usc-layer/1` (`provenance/schema/usc-layer-1.schema.json`,
`provenance.layer.validate`): spans `{t, s, k, b, ref, orig, sic}` that tile the stream, a closed
list of sources, the note paragraphs and footnotes the spans point to, and the blocks. `provenance/`
builds layers from what this site and the statutes site serve over HTTPS: collect, one
`claude-opus-5-6` request per section (ADR-0129) through Message Batches, a check and build with no model, a
second request that reviews it. It imports the parsers and nothing from `api/`, `storage/` or `db/`.
The golden layer is `tests/fixtures/layers/t20-s1681.layer.json`, rebuilt by
`scripts/layer_fixture.py`. 7 of Title 16's 5,095 sections hold two provisions under
one identifier; a request names the second `j~2` and a layer repeats the block id.

**Layer files are published in sets and served from a directory** (ADR-0102). Under
`s3://uscode-mirror-dreamproit/usc/layers/v1/`: `objects/{layer}/{aa}/{content_hash}.{version}.json.gz`
(`version` is the first 16 hex digits of the file's SHA-256, so no object is written over) and
`sets/{set-id}/manifest.json.gz` (`usc-layer-set/1`). `python -m provenance publish --set ID`
writes that layout under `data/layers/publish` (`provenance/publish.py`). A set is published by a
`published` member in its descriptor, `provenance/sets/{id}.json`, which names the manifest's
digest. `deploy/layers-sync.sh` (`deploy/layers_sync.py`, standard library only) runs in
`deploy-on-box.sh`: it checks every file of every published set under `$DATA_ROOT/layers` against
its digest, fetches what is missing, and writes `live.json` with the sets that are whole;
`--stage ID` fetches a set no descriptor publishes. `storage/layers.py` (`LayersRepository`,
`DirectoryLayers`, `NoLayers` when `LAYERS_DIR` is unset) reads that directory with no database:
an index of the live sets in memory, re-read when `live.json` changes, checked at most every five
seconds, and each file's digest compared on every read. `api/layers.py` serves
`GET /api/v1/layers`, `/api/v1/layers/{name}/version/{content_hash}` and
`/api/v1/layers/{name}/us/usc/{identifier}`, with `?set=` for a staged set and `?v=` for the
version; the published gzip bytes are the body. A section answer has `layers`
(`{name, version, href}`), and the JSON answer's `ETag` is the content hash followed by each
layer's version. The object key rule is written in the publisher, the sync script and the store,
held equal by `tests/test_layers.py`.

**A section page marks its text from a sources layer when the reader opens the Sources control**
(ADR-0103, guide chapter 11). `layerOffers` in `frontend/src/lib/layers.ts` offers a control when
the page shows the newest release point of its title, the section answer lists the layer and
`SOURCES_ENABLED` is true; `?set={id}` on the page's address offers a staged set's layer.
`LayerControl.astro` is a `<details>` after `CompareWith` whose inline script fetches the layer
file and the view's code together when it is first opened. The code is `frontend/src/layers/`
(`engine.ts`, `sources.ts`, `view.ts`, `index.ts`); `LayerCodeHeld.astro` writes its script tag
inside a `<template>`, so a page load requests neither. `?view=sources` opens the control on
arrival and the key `o` toggles it through a cancelable `usc:layer` event. `engine.ts` reads the
article's text nodes outside the source credit and the notes, refuses a layer whose length, SHA-256
or spans are not that text, wraps ranges in `<mark class="lyr …">` and puts the original text nodes
back when the view is closed. Marks: `lyr--t1` to `lyr--t6` for amending Acts (a fill and a line
style each, tokens `--mark-1` to `--mark-6` and their `-line` forms in both themes), `lyr--base`,
`lyr--ed` (`--mark-ed`), `lyr--under`, `lyr--open`, `lyr--sic`, `lyr--at`; a key before a passage
is `::before` content. The card is `div.lyrcard[role="dialog"]`, a sheet below 40em. The control's
panel holds the options of what is marked; the list of sources and **Sources by provision** are in
`details.lyrlist` after the article (`LayerList.astro`), closed on every load, and either
disclosure fetches the layer when first opened (ADR-0126).
`contrast.json` is **55 pairs, 110 checks, 0 failures**. The section route's inline script is
53,970 bytes (budget 54,500) and the code fetched on opening is 23,141 bytes under its own ceiling,
`on_demand.layers` in `docs/js-budgets.json`. `provenance/store/` holds the set
`demo-hand` (16 U.S.C. 1241 and 20 U.S.C. 1681, the golden fixtures), written by
`scripts/layer_fixture.py`; `deploy/layers_sync.py` takes `--from` more than once and
`deploy/layers-sync.sh` reads `provenance/store` before S3. `make ci-layers` syncs that store into
`data/layers/live`, which the compose file's `api` reads, and `make ci-data` and `make dev-data`
run it. Two traps: **Astro writes a processed `<script>` at the start of the slot its component is
rendered in**, outside a `<template>` written around the component, so the tag is held by
rendering the slot to a string; and **a control inside the card is detached by its own click
handler**, so the document's click listener tests `event.composedPath()` and not
`contains(event.target)`.

**A set is built on the box by `deploy/layers-build.sh` and staged** (ADR-0105).
`bash deploy/layers-build.sh SET` runs `python -m provenance run --set SET --wait 1200
--count-stored` and `publish` in a one-off `api` container with the `layers` dependency group,
copies `publish/objects`, `publish/sets/SET` and the model's answers under
`s3://uscode-mirror-dreamproit/usc/layers/v1/` (`objects/`, `sets/`, `model/`), and runs
`deploy/layers-sync.sh --stage SET`. A run that is still waiting for its batch exits 75, and the
cron entry (`7,37 * * * *`, `--resume`) runs it again: `batches.Store` keeps each open batch in
`model/open/`, and a second run sends nothing a second time. A request that did not succeed is
stored as its answer. The collector tries a request to either site four times when the connection
drops or the site answers 429 or 5xx, and keeps no such answer in its cache (`provenance/http.py`).
The exception is an address that answers 500 at every try while the site answers 200 for the last
address the run read from it: that 500 is cached as the address's answer, `Fetcher.failed` lists
it, and a reference read that way has no statute text (ADR-0105's addendum;
`/us/pl/106/113/dB/s1007/a/7/dA/tVIII/s802/d`, which the credit of 19 U.S.C. 2604 cites).
State is `$DATA_ROOT/layers-build/state/{building,built,stopped}/SET`, and
the work directory is `$DATA_ROOT/layers-build/run` (`LAYERS_WORK_DIR`). The key is
`LAYERS_ANTHROPIC_API_KEY` in the box's `.env`. A set's manifest names `built` and its `report`
(`sets/{id}/report.json.gz`), the sync checks the report like a member, and `/api/v1/layers` lists
each set's manifest `sha256` and serves `/api/v1/layers/sets/{id}/manifest` and `/report`.
`python -m provenance record --set ID --write` reads a staged set from the site into its
descriptor, and `--store provenance/store` copies its manifest, report and layers into the store,
each compared with its digest (ADR-0105's addendum of 2026-12-09: `make ci-layers` exits 1 for a
published set the store does not hold). A build uses `claude-opus-5-6` and the prompts `attribute-5`, `review-5` and `method-5` (ADR-0133); a changed prompt
gets a new number. `run --refresh` reads the Code's sections again whatever the cache holds. The
script refuses a set whose descriptor has `published`. `provenance/sets/t42-01.json` to `t42-04.json` are
four parts of Title 42 for that script. `t42-01` is built (75 of 79 sections; 42 U.S.C. 98, 201,
203 and 233 are held; 184 requests, $5.63, $0.0712 a section) and copied into `provenance/store`,
and so is `t42-02` (787 of 813 sections; 1,808 requests, $62.06, $0.0763 a section), copied on
2026-12-16. `t42-03` and `t42-04` (chapter 7, subchapters I to X) were built in a session, and
each chapter after chapter 7 is a set of its own, `t42-ch8` to `t42-ch165`: 134 sets, each with
`published`.

**A run can take its answers from the session that runs it** (ADR-0106). `python -m provenance
run --set ID --session` writes each request under `{LAYERS_WORK_DIR}/session/{set}/`
(`instructions/`, `schemas/`, `requests/{id}.md`, `pending.json`), reads `answers/{id}.json`, and
exits 75 while an answer is missing; it sends nothing and reads no key. `python -m provenance
check-answer CITATION FILE` checks an attribution answer (`--review REQUEST FILE` a review). The
report has `priced_as: "session"` and `answers`, the answers each step read. A descriptor's
`findings` (citation → sentences) returns a section once more after the review's own return, and a
section the next review disputes is held. `provenance/store` holds 307 sets: `demo-hand`,
`t20-ch38` (9 sections), `demo-sections` (21), `t27` (20 of Title 27's 22 in force),
`t27-s203-s207` (the other 2, ADR-0108), `t18a` (Title 18 Appendix, 26), `t24` (Title 24's 59
in force, ADR-0110), `t52` (168 of Title 52's 170 in force other than 10301; 20301 and 30111
are held), `t45` (210 of Title 45's 213 in force; 231a, 362 and 744 are held), `t8` (269 of
the 286 sections of Title 8 in force), `t8-2` (10 of 13 more, built with ADR-0114's collector;
1201, 1255 and 1356 are held), `t47` (402 of Title 47's 403 in force; 504 is held), `t30`
(579 of Title 30's 580 in force; 39 is held), the three built again with ADR-0116's
collector, `t8-3` (90 of 91; 1356 is held), `t47-2` (91) and `t30-2` (23 of 26; 226, 613 and
1232 are held and keep their layers of `t30`), `t29` (708 of Title 29's 715 in force; 213,
705, 713, 714, 715, 721 and 1055 are held), `t29-2` (34 sections of Title 29 built again with
the collector of ADR-0116's addendum, 705, 713, 714 and 715 among them), `t34` (785 of
Title 34's 786 in force; 20101 is held), `t19` (871 of the 873 sections of Title 19 in force
other than 1202, which has no source credit; 1451 and 2703a are held), `t42-01` (75 of the
79 sections of Title 42's first part, built on the box through Message Batches, ADR-0105),
`t50` (931 of the 938 sections of Title 50 in force other than 4565, whose text is over 12,000
words; 1871, 3079, 3520, 3803, 3806, 3809 and 4025 are held), `t2` (1,017 of Title 2's
1,028 in force), `t2-2` (12 of the 13 sections of Title 2 whose credit cites a joint
resolution by its number, ADR-0119; 137c is held, and 6112 and 6117 are held in `t2`), `t48`
(382 of Title 48's 383 in force; 1986 is held), `t15-sb` (171 of the 174 sections in force
of Title 15's chapters 14A, 14B, 95 and 97 other than 636, 637 and 638, whose texts are over
12,000 words; 644, 648 and 662 are held), `held-1` (31 of the 33 sections those sets held on
2026-12-09 other than 15 U.S.C. 644, ADR-0121; 42 U.S.C. 203 and 50 U.S.C. 3806 are held),
`t34-2` (134 sections of `t34` on their versions of 119-154, ADR-0122), `t34-3` (the 8 other
sections of Title 34 with a version of 119-154), `t34-r119-154` (30 more sections of Title 34
on their versions of 119-154, carried from `t34`, ADR-0141), `t6` (549 of Title 6's 552 in force),
`held-2` (the other 3: 6 U.S.C. 464c, 563 and 571, ADR-0121), `t1`, `t9` and `t4` (the 39,
33 and 47 sections in force of Titles 1, 9 and 4, each enacted as positive law by an Act of
July 30, 1947), `t35` (the 168 sections in force of Title 35, enacted as positive law by
the Act of July 19, 1952, ch. 950), `t3` (the 58 sections in force of Title 3, enacted as
positive law by the Act of June 25, 1948, ch. 644), `t17` (146 of the 149 sections in force
of Title 17 other than 115, whose text is over 12,000 words), `held-3` (17 U.S.C. 109, 119 and
701, which `t17` held, ADR-0121 and ADR-0124), `t17-s115` (17 U.S.C. 115), `t5-01` to `t5-06`
(1,103 of the 1,126 sections in force of Title 5 other than 3108, whose credit has no reference:
178 of 181, 217 of 218, 223 of 230, 150 of 153, 244 of 253 and 91 of 91), `held-4` and
`held-5` (the 14 and 9 sections those six held), `t42-02` (787 of the 813 sections in force of
42 U.S.C. chapter 6A, subchapters II to IX, built on the box through Message Batches),
`t42-ch6a-1` to `t42-ch6a-3` (502 of the 513 sections in force of chapter 6A, subchapters X to
XXXI: 159 of 164, 209 of 213 and 134 of 136), `t42-ch6a-4` (23 of the 27 sections of chapter 6A
that `t42-01`, `held-1` and `t42-02` held, 42 U.S.C. 203 among the 23), `held-6` (the 15
sections those four held), `t42-ch21` (78 of the 81 sections in force of 42 U.S.C. chapter 21,
Civil Rights, other than 2000d to 2000d–7 and 2000e–2, which `demo-sections` holds),
`held-7` (the 3 it held: 42 U.S.C. 1997e, 2000e–4 and 2000e–5), `t42-03`, `t42-04` and
`t42-ch7-1` to `t42-ch7-3` (521 of the 572 sections in force of 42 U.S.C. chapter 7, Social
Security, other than the 20 whose text is over 12,000 words: 35 of 47, 143 of 149, 141 of 151,
108 of 124 and 94 of 101), `held-8` (45 of the 51 sections those five held), `held-9` (5 of the
6 `held-8` held), `held-10` (42 U.S.C. 1395y, which `held-9` held), `t42-ch21a` to `t42-ch21g`,
`t42-ch45`, `t42-ch50`, `t42-ch55`, `t42-ch63`, `t42-ch63a`, `t42-ch65`, `t42-ch68`, `t42-ch76`,
`t42-ch82`, `t42-ch86`, `t42-ch103`, `t42-ch110`, `t42-ch114`, `t42-ch126`, `t42-ch133`,
`t42-ch144` and `t42-ch157` (690 of the 709 sections in force of those 24 chapters of Title
42), `held-11` (17 of the 19 those sets held), `held-12` (the other 2: 42 U.S.C. 6923 and 9611),
and `t42-ch103-2` and `t42-ch103-3` (6 and 6 sections of chapter 103 that Pub. L. 99–499 added,
with that Act as the base of their headings; the two sort after `t42-ch103` and supply those
sections), and `t42-ch85` and `t42-ch116` (the 177 sections in force of 42 U.S.C. chapter 85,
Air Pollution Prevention and Control, other than 7412 and 7545, and the 18 of chapter 116,
Emergency Planning and Community Right-To-Know), the 107 other sets of one chapter from
`t42-ch8` to `t42-ch165` (3,672 of the 3,676 sections in force of those chapters other than 42
U.S.C. 1437f, 1786 and 6295), `held-13`, `held-14` and `held-15` (the other 4: 42 U.S.C.
1501, 9877, 1864 and 10270), and `t42-long-1`, `t42-long-2`, `t42-long-3` and `held-16` (the 25
sections of Title 42 whose text is over 12,000 words, asked in parts, ADR-0132: 13, 5, 5 and 2).
With them every section in force of Title 42 has a layer: 6,673.
`t54` is the 366 sections in force of Title 54, built in a session on 2026-12-23 by
`claude-opus-5-6` workers on the fifth prompts (ADR-0133): all 366 passed their first review.
`t16-01` to `t16-11`, `t16-long` (16 U.S.C. 1244 and 1274, asked in parts) and `held-17` are
4,459 of the 4,461 sections in force of Title 16, built the same way on 2026-12-23: 4,399
passed their first review, 56 their second, and 16 U.S.C. 430i, 460l–18, 515 and 1002 passed
in `held-17` on a reader's findings. `demo-hand` holds 16 U.S.C. 1241, and 16 U.S.C. 616,
whose credit has no reference, has no layer.
`t33-01` to `t33-04`, `t33-long` (33 U.S.C. 1321 and 1322, asked in parts) and `held-18` are
the 1,322 sections in force of Title 33, built the same way on 2026-12-23: 1,301 passed their
first review, 17 their second, and 33 U.S.C. 449, 686, 893c and 2315a passed in `held-18` on a
reader's findings.
`t43-01` to `t43-04` and `held-19` are the 1,184 sections in force of Title 43, built the same
way on 2026-12-23: 1,177 passed their first review, 6 their second, and 43 U.S.C. 421c passed
in `held-19` on a reader's finding.
`t25-01` to `t25-03` and `held-20` are 1,182 of the 1,184 sections in force of Title 25, built
the same way on 2026-12-23: 1,161 passed their first review, 18 their second, and 25 U.S.C.
1801, 2411 and 5346 passed in `held-20` on a reader's findings. 25 U.S.C. 5807 has no source
credit and no layer, and 25 U.S.C. 5329 is the set `t25-s5329`.
`t21-01`, `t21-02`, `t21-long` (21 U.S.C. 355 and 360b, asked in parts) and `held-21` are the
664 sections in force of Title 21, built the same way on 2026-12-24: 639 passed their first
review, 22 their second, and 21 U.S.C. 360nn, 379j–42 and 392 passed in `held-21` on a reader's
findings.
`t20-01` to `t20-04`, `t20-long` (20 U.S.C. 1078 and 6311, asked in parts) and `held-22` are the
1,555 sections in force of Title 20 outside chapter 38, built the same way on 2026-12-24: 1,512
passed their first review, 39 their second, and 20 U.S.C. 76h, 927, 1066a and 1232g passed in
`held-22` on a reader's findings.
`t12-01` to `t12-04`, `t12-long` (10 sections, asked in parts), `held-23` and `held-24` are the
1,685 sections in force of Title 12, built the same way on 2026-12-24: 1,608 passed their first
review, 74 their second, 12 U.S.C. 288 and 2132 passed in `held-23` on a reader's findings, and
12 U.S.C. 1715l passed in `held-24`.
`t26-01` to `t26-05`, `t26-long` (11 sections, asked in parts), `t26-s7511` (26 U.S.C. 7511,
which Pub. L. 119–161 added on Dec. 9, 2026) and `held-25` are the 1,901 sections in force of
Title 26, built the same way on 2026-12-24: 1,830 passed their first review, 67 their second,
and 26 U.S.C. 582, 860C, 1355 and 5207 passed in `held-25` on a reader's findings. No request
has a text of the Act of Aug. 16, 1954, ch. 736 (68A Stat.), which the Statutes at Large site
does not hold.
`t15-01` to `t15-06`, `t15-long` (15 U.S.C. 78c, 636, 637, 638 and 644, asked in parts) and
`held-26` are 2,326 sections in force of Title 15, built the same way on 2026-12-24: 2,286
passed their first review, 38 their second, and 15 U.S.C. 77c and 78f passed in `held-26` on a
reader's findings. With `demo-sections`, `t15-sb` and `held-1` every section in force of Title
15 has a layer: 2,507.
`t7-01` to `t7-06`, `t7-long` (7 U.S.C. 2, 136w–8 and 1508, asked in parts) and `held-27` are
the 2,465 sections in force of Title 7, built the same way on 2026-12-24: 2,407 passed their
first review, 54 their second, and 7 U.S.C. 6f, 950bb, 1926 and 7508 passed in `held-27` on a
reader's findings.
`t22-01` to `t22-07` and `held-28` are the 2,984 sections in force of Title 22, built the same
way on 2026-12-24: 2,928 passed their first review, 50 their second, and 22 U.S.C. 214, 1452,
2221, 2295b, 2370 and 4071d passed in `held-28` on a reader's findings. 22 U.S.C. 2021 to 2026
were attributed again under ADR-0136.
`t11` is the 278 sections in force of Title 11, built the same way on 2026-12-24 with the
collector of ADR-0138: 275 passed their first review and 3 their second.
`t28-01` and `t28-02` are the 766 sections in force of Title 28, built the same way on
2026-12-24: 750 passed their first review and 16 their second.
`t18-01` to `t18-03` and `held-29` are the 1,321 sections in force of Title 18, built the same
way on 2026-12-24: 1,294 passed their first review, 24 their second, and 18 U.S.C. 112, 1116 and
2258A passed in `held-29` on a reader's findings.
`t8-long` (8 U.S.C. 1101, 1153, 1182 and 1184) and `t50-long` (50 U.S.C. 4565) were asked in
parts on 2026-12-24, `t50-s3806` is 50 U.S.C. 3806 attributed again on the fifth prompts,
`t25-s5329` is 25 U.S.C. 5329 on the text the site serves since ADR-0137's pass, and `t5-s3108`
and `t8-s1104` are 5 U.S.C. 3108 and 8 U.S.C. 1104 (ADR-0139). With them every section in force
of Titles 5 (1,127), 8 (286) and 50 (939) has a layer.
`t23` is the 149 sections in force of Title 23, `t46-01` to `t46-03` the 1,004 of Title 46 and
`t49-01` to `t49-04` the 1,311 of Title 49, built the same way on 2026-12-30 with the collector
of ADR-0142: 147, 997 and 1,296 passed their first review and 2, 7 and 15 their second, and no
section was held. 65, 821 and 990 of their requests hold the section as its own Act sets it out
(`scripts/layer_audit.py`).
The
nineteen from `t20-ch38` to `t19` were built from 2026-12-06 to 2026-12-09 by `claude-opus-5-5`
workers of a Claude Code session, whose briefs are in `provenance/session/`, and `t1`, `t9`,
`t4`, `t35`, `t3` and `t17` the same way on 2026-12-12: the 119 sections of the first three passed their
first review, and 155 of Title 35's 168 passed their first review and 13 their second. `t3` and
`t17` were built with the collector of ADR-0123: 56 of Title 3's 58 passed their first review
and 2 their second, and 139 of Title 17's 149 passed their first review and 7 their second.
`held-3` and `t17-s115` were built in the same session: the three sections of `held-3` passed the
review of their return on a reader's findings, and 17 U.S.C. 115 passed its first review. The
six sets of Title 5 were built the same way on 2026-12-12 and 2026-12-13: 1,056 sections passed
their first review and 47 their second, and the 23 of `held-4` and `held-5` passed the review of
their return on a reader's findings. `t42-ch6a-1` to `t42-ch6a-4` were built the same way on
2026-12-16: 474 of their 540 sections passed their first review and 51 their second, and the 15
of `held-6` passed the review of their return on a reader's findings. `t42-ch21` was built the
same way on 2026-12-16: 75 of its 81 sections passed their first review and 3 their second, and
the 3 of `held-7` passed the review of their return on a reader's findings. The findings of 42
U.S.C. 1997e give the headings of Pub. L. 104–134, title VIII, § 803(d), read from the Statutes
at Large site, which the section's request does not hold. The five sets of chapter 7 were built
the same way on 2026-12-17: 414 of their 572 sections passed their first review and 107 their
second. 45 of the 51 sections of `held-8` passed the review of their return on a reader's
findings, 5 of the other 6 passed in `held-9` on findings that take in that review, and 42 U.S.C.
1395y passed in `held-10` on findings that take in the review of `held-9`. The 24 sets from
`t42-ch21a` to `t42-ch157` were built the same way on 2026-12-19: 631 of their 709 sections
passed their first review and 59 their second, 17 of the 19 of `held-11` passed the review of
their return on a reader's findings, and the other 2 passed in `held-12`. The Statutes at Large
site holds no Pub. L. 99–499, and the findings of 42 U.S.C. 9604, 9611 and 9614 and of
`t42-ch103-2` and `t42-ch103-3` give that Act's words from the Statute Compilations on that
site (`/us/sComp/96/510`). `t42-ch85` and `t42-ch116` were built in a session on 2026-12-23 by
`claude-opus-5-6` workers on the fourth prompts (ADR-0129): 170 of chapter 85's 177 sections
passed their first review and 7 their second, and the 18 of chapter 116 passed their first, each
with its section of Pub. L. 99–499 read from the Statute Compilation (ADR-0130). The 107 other
chapter sets were built in that session the same way: 541 sections of 19 chapters on housing
(521 passed their first review and 19 their second), 708 of 24 chapters on nutrition, health
and social programs (676 and 31), 2,113 of 38 chapters on energy and science (2,065 and 46)
and 314 of the 26 other chapters (308 and 6). The 4 sections held passed in `held-13`,
`held-14` and `held-15` on a reader's findings. `t50`, `t2`, `t2-2`,
`t48`, `t15-sb`, `held-1`, `t34-3`, `t6` and `held-2` were
built on 2026-12-09 through Message Batches with `run --set ID --offline --count-stored --wait N`
from a Claude Code session (ADR-0105's addendum): billed $47.92, $37.94, $0.53, $12.09, $19.89,
$17.33, $2.13, $19.87 and $0.58. `scripts/layer_cost.py` fits a section's bill to the input
tokens of its attribution request over the nine sets built through batches other than `held-1`
and `held-2`, `t42-02` among them: $0.013658 per 1,000 tokens less $0.058954 (`docs/verification/layer-cost.json`). Where two sets hold
a section, the set that sorts last supplies it (`storage/layers.py`). `scripts/layer_fixture.py` replaces `demo-hand`'s files
alone, and `tests/test_layers.py` checks every set the store holds.

**A review after a reader's return reads the reader's findings** (ADR-0121, amending ADR-0106).
A descriptor with `"review": "informed"` puts a section's `findings` in the request of the review
that follows the return on them, after the entries and under the heading `A READER'S FINDINGS`
(`review.params(packet, entries, findings=…)`). A dispute or a missed change in that review holds
the section, the prompts are unchanged, and the report has `"review": "informed"`. A run of a set
without the key reads the store as before. `provenance/sets/held-1.json` is the 33 sections held
on 2026-12-09 in the sets of Titles 2, 8, 15, 19, 29, 30, 34, 42, 45, 47, 48, 50 and 52 other
than 15 U.S.C. 644: four lists of findings, 110 requests in 13 batches, 31 passed. 42 U.S.C. 203
is held on a fault of the check: its third mark is the letter “s”, and every `within` that occurs
once in the segment holds that letter twice (`Segment.locate` in `provenance/packet.py`). 50
U.S.C. 3806 is held on seven disputes. `provenance/sets/held-2.json` is the three sections `t6`
held. The request of a return holds the last review's findings with the reader's, so a finding
that keeps an answer against that review says that the review's finding is set aside.

**A run reads the answer stored for the same request at an earlier release point** (ADR-0122).
A request's second line is `Release point: {label}`, and the store names an answer by the digest
of its request. `python -m provenance run --carry-from LABEL` looks up a request the store does
not answer with that line reading `LABEL` (`attribute.at_release`), stores the answer it finds
for the request with `carried` and reads it (`batches.run(…, earlier=)`); the report has
`carried_from` and `carried`. A request that differs in anything else waits in a session and is
sent otherwise, so a carry is run with `--session` first. The site lists a layer for the version
it was built on, and release point 119-154 gave 143 sections of Title 34 a newer version (133
`structure`, 7 `notes`, 2 `text`, 1 new). `t34-2` is the 134 members of `t34` whose requests are
those of 119-121 but for that line, and `held-1` holds 34 U.S.C. 20101 on its version of
119-154. 34 U.S.C. 10152, 10251, 10281, 10381, 21112, 21116 and 30109 changed in their text or
notes and 21132 is new: the eight were sent to the model and are `t34-3`. A release point that changes a
built title is found by reading the site (`/api/v1/search?q=title:34&sort=recent`), and
`run --refresh` reads a set's sections again.

**A layer is carried to a newer version with the same material, and a daily run finds the
sections** (ADR-0141, amending ADR-0122). `python -m provenance refresh` (`provenance/refresh.py`)
reads the site's coverage of its layers (`/api/v1/layers/sources/coverage`, ADR-0140) for each
title `provenance/store` has a layer of, and judges each section in force that has no layer in
the store for the version the site serves. A section with a layer for an earlier version is read
at both versions (`collect.read`, the reading `collect` builds its packet from): where the two
have the same material (`Reading.material()`: the text stream, the footnotes' words and places,
the heading, the source credit and the notes a request holds, without the release point's label,
the `content_hash`, the XML and a footnote's id), the earlier layer is written for the newer
version with its `content_hash` and `release`. `--write` writes a title's carried layers as the
published set `t{title}-r{release}`, whose report has `"method": "carried"`, and lists the
sections whose material differs and the sections a release point added in the descriptors
`t{title}-r{release}-new` and `-new-long` (`"parts": 6000`). `refresh --build` builds those sets
with `run`'s steps and writes what passes under the store; it builds nothing where more than
`--limit` sections wait (25, and 0 for no limit) or where no key is set and `--session` is not
given, and a section a build did not pass is held and listed in no further set for that version.
`.github/workflows/refresh-layers.yml` runs both daily at 10:17 UTC, commits `provenance/sets`
and `provenance/store` on the branch `layers-refresh` and opens a pull request, or comments on
the open one. It builds only where the repository has the secret `LAYERS_ANTHROPIC_API_KEY`.
Its first run, on 2026-12-25, carried 30 sections of Title 34 at 119-154 as `t34-r119-154`,
each with a version that differs from the one at 119-121 in a footnote's XML id alone
(`fn002036` and `fn002037` in 34 U.S.C. 10449), and pushed the branch. `gh pr create` answered
`GitHub Actions is not permitted to create or approve pull requests`, and the pull request was
opened from the branch by hand: a run opens its own only with the repository setting "Allow
GitHub Actions to create and approve pull requests". ADR-0122's search by `sort=recent` had not
listed the 30: each took a version the corpus first stored at 116-282not260, 118-44 or 118-65.
`scripts/layer_refresh_check.py` replays
Title 34 from 119-121 to 119-154 (`docs/verification/layer-refresh.json`): 134 sections
carried, each layer byte for byte `t34-2`'s file, and 7 not carried and 1 new, the members of
`t34-3`.

**The Sources card links its Act by name and a key is a full year** (ADR-0107, amending
ADR-0103). A source's key is `1974`, or `1976a` and `1976b` for two Acts of one year. The card's
label is the link to the Act on the statutes site, and the card has a sentence on a passage's kind
only for the enacting Act's words and for a change the editors made under a law. No share of the
text is computed.

**Words the page does not display are in no passage of the Sources view** (ADR-0112, amending
ADR-0103). The article holds the section's number and heading with `display: none`, since the
page's `<h1>` prints them. `start()` in `frontend/src/layers/view.ts` finds the spans whose every
word is in an undisplayed element and passes them to `model(layer, displayed)`: such a span has
`runOf` -1, gets no mark and no card and is not counted among a source's passages, and its words
still count toward its source and in **Sources by provision**. The card and a passage's key go on
the passage's first displayed mark.

**A note's list of changes governs a provision an Act reprinted** (ADR-0108, amending ADR-0101's
method). Where the Code's note lists the separate changes an Act made, the provision keeps its
base and each change is a mark, although the Act's text says "amended to read as follows"; the
restating Act is the base where the note says "amended generally" or no note describes the change.
A note that says an Act substituted one Code word for another gives the word to that Act. The
smallest run that changed can be part of a word or a date ("July" in "July 1, 1936"), and a word
the Code uses in place of the Act's word is marked whole ("subchapter", not "sub"). These are
`method-3`, `attribute-3` and `review-3`; the 50 layers built under `attribute-2` stay as published.

**A page's links follow its address, and a pin to the newest release point is outside the shared
budget** (ADR-0109, amending ADR-0104). `linkRelease(asked, served)` in `frontend/src/lib/pinned.ts`
is the release point a page's links carry: the one that answered when the address had `?release=`
or `?date=`, and none otherwise. The section and table-of-contents page passes it (`linked`) to the
breadcrumb, the section bar, the keyboard map, the chapter rail, the previous and next cards,
`render()`'s `release`, the entries of a table of contents, the Source XML and JSON links and the
citation URL line; `selected`, the release point that answered, goes to the API calls, the release
band, the print header, the copy column and `render()`'s `printRelease`. `Base` and `ChapterRail`
take `release` and `linkRelease`. The hover card (`pages/preview/`) applies the same rule. In
`middleware.ts`, `NewestReleases.isNewestPin(url)` takes a request under one title whose only pin
is `?release=` out of ADR-0104's budget when that label is the head of `cachedReleases(title)`; it
waits at most 500 ms, and a late or failed list counts as unknown for 30 seconds. An older release
point, `?date=`, `/app/diff/` and `/app/versions/?from=` draw on the budget as before.
`frontend/tests/e2e/links.spec.ts` holds the link rule and `frontend/tests/pinned.test.ts` the
budget's.

**A section of an appendix title is cited by its law, and the Revised Statutes are a source**
(ADR-0110). `citation_of` in `provenance/collect.py` writes `Pub. L. 96–456, § 1 (18 U.S.C. App.)`
for `/us/usc/t18a/pl/96/456/s1` (and `Act of May 18, 1917, ch. 15, § 212 (50 U.S.C. App.)` for the
act form); each law in an appendix title numbers its sections from 1. A set's descriptor lists a
section by a citation `/api/v1/citation` resolves or by an identifier that begins `/us/usc/`, and
`check-answer` takes either. `/api/v1/us/usc/t18a` answers 404, so the title's sections come from
`/api/v1/search?q=title:18a&sort=citation`. Where a source credit cites the Revised Statutes
(`R.S. § 4807`, printed as words with no reference), `_revised_statutes` adds the source `rs`:
kind `law`, the credit's citation as its label, title `Revised Statutes`, enacted `1874-06-22`, no
`href`, statute text `none`. A layer writes a law's `href` only when it has one, and the reader
shows that source unlinked under the key `1874`.

**A joint resolution a source credit cites by its number is a source** (ADR-0119, amending
ADR-0101's collector). A credit cites a resolution of the years before 1941 as `May 28, 1908,
No. 30, 35 Stat. 578`, `Nov. 12, 1903, P. Res. No. 1` or `Joint Res. No. 9, Jan. 27, 1894`, with a
reference for the page alone, and the Statutes at Large site holds no law on those pages.
`_resolutions` in `provenance/collect.py` adds a source for each: id `res-1908-05-28-no30`, kind
`law`, label `Joint Res. of May 28, 1908, No. 30`, the date, the page as `stat`, no `href` and
statute text `none`. It stands where the credit names it, and a credit that begins with one names
no Act as the section's own. 31 sections in force have such a credit, 13 of them in Title 2;
`provenance/sets/t2-2.json` lists those 13. The requests of no other section of
`t50` or `t2` change.

**A footnote of the Code is a raised marker, a note the marker opens, and a list after the text**
(ADR-0113). The source writes the note beside its first marker (`<ref class="footnoteRef">` then
`<note type="footnote">` in USLM 1.x, `<footnote>` in 2.x); 885 notes in 719 of Title 16's 5,095
sections. `render()` writes the marker as `<sup class="fnref"><button popovertarget>`, labelled
"Footnote 1" and described by the note (`aria-describedby`, and the note's text as its `title`),
and the note where the source has it as `<span class="fn" popover role="note">`, so the text
stream (ADR-0101) and every published layer are unchanged. The browser opens and closes the note
on a click, a tap, `Enter` and `Escape`. `FootnoteHover.astro` (1,615 bytes of inline script, on
the section page and `/app/design`) opens the same card when a mouse rests on the marker for
300 ms, with `showPopover({ source })`, and closes it 250 ms after the pointer has left both the
marker and the card; a click keeps it; it takes the `title` off a marker the pointer reaches.
Open, the note is a
card at the marker from 40em (CSS anchor positioning, `position: fixed`) and a sheet along the
bottom of the window below 40em or without anchor positioning; without `popover` it stays hidden.
The notes are listed in a third disclosure, `details.uslm-footnotes#section-footnotes`, before the
source credit, each row with a link back to its marker, and **In this section** has a
**Footnotes** row. Ids are by position (`footnote-N`, `footnote-N-text`, `footnote-N-ref`,
`footnote-N-ref-K`) and written under `RenderOptions.anchors`; the hover card and a further
occurrence get a plain `<sup>` and a `hidden` note. `sectionHeading()` gives a section's heading
without a footnote on it, for the title, the breadcrumb, the section bar and the hover card, and
the `<h1>`'s markup, in which the footnote is the same button with its popover beside it. The copy
control leaves out markers, notes and the list. With the Sources view on, the marks inside a
marker and its note are drawn as plain text and take no pointer.

**A stored `num` and `heading` leave out the footnotes set in them** (ADR-0113, decision 11).
`_label` in `ingest/base.py` reads a `<num>` or a `<heading>` without a footnote's reference mark
or its body, for a section record and for the structure pass; `labels(fragment)` is the same pair
from a stored fragment, and `outline()` in `uslm.ts` reads a provision's the same way. `python -m
ingest headings [--dry-run] [--no-structure]` (`ingest/headings.py`) reads the stored rows again:
a section version is parsed only when `footnote` comes before the first `/heading>` in
`left(xml, 2000)`; the levels above come from each title's newest loaded file under
`data/releases`, for nodes whose `last_release_id` is that release point. It writes the rows that
differ, sends their search documents a partial update (`update_section_labels`,
`update_structure_labels`) and computes the changed sections' version-change rows again. On
Titles 16 and 27 it parsed 4 of 5,142 versions and changed 4. `deploy/deploy-on-box.sh` runs it
once, never fatal, under `timeout 900`, and records it in `$DATA_ROOT/headings-footnotes.done`;
it has not run on the box (`docs/deploy-status.md`).

**A cited section is read in the division the Code names, and a Codification note's "based on" law
is a source** (ADR-0114, amending ADR-0101's collector). The Statutes at Large site answers a
reference by number alone (`/us/pl/104/208/s306/a/1`) with `resolution: "section_number"`: the
first section of that number in the law, here division A's, where the Code cites division C's.
`_statute_text` in `provenance/collect.py` takes such a section only when it is in the division
the Code names for it: the one in the reference's own path (`_above`), else the one the source
credit lists the section under (`_placed`, which reads the credit's words: `div. C, title III, §§
305(a)(3), 306(a)(1)`), else the one division the Code names for the law in the section.
Otherwise `_sections_in` reads the site's `children` lists of the named title, then of its
division (at most `PARTS_READ`, 120, parts), and takes the one section of that number there; with
none or several the provision has no statute text and the packet says why. Where the Code names
no division the section found by number is taken. An identifier the site holds several sections
under (`occurrences` above 1) gives no text. `_sources` adds a law named in a Codification note's
paragraph that says what the text was "based on" (8 U.S.C. 1231(i) and Pub. L. 103–322), and a
law cited more than once without a section has one text. The prompts are unchanged.

**The Act text read for a section is the section as the Act enacted or added it** (ADR-0116,
amending ADR-0101's collector and ADR-0114). `_read_credit` in `provenance/collect.py` reads the
source credit's words between its references. A section the credit prints as words under a
referenced division or title (`div. C, title III, §§ 305(a)(3), 306(a)(1)`) is read like a
reference. `formerly § 412` after a reference is the number the section was enacted under, and
the text is read there. The law after `as added` is the section's own law, and the credit's first
law otherwise; where a later law added the section, the first law has no text and the packet says
so. A cited provision longer than `STATUTE_CHARS` (12,000) that sets out a section in quoted text
under one of the section's own numbers is read as that section (`_set_out_in`, from the site's
`?format=xml`, which `Fetcher.text` fetches and caches), and a text of the section's own law is
carried to `SECTION_CHARS` (60,000). A section that a law of at most `SETTING_OUT` (3) sections
sets out, and does not have as its own, is read from the section that sets it out (the Act of
Feb. 25, 1913, ch. 72, § 2, for 30 U.S.C. 3). A text over `STATUTE_CHARS` that contains another
kept text of the law over that length, or is contained in one, is dropped. The element names of an
Act's XML are `Uslm2Parser.elements` (`ACT`). The prompts are unchanged. Most packets change, so a
build that is waiting on a batch when the change is deployed sends its changed requests again.
`provenance/sets/t8-3.json` (91 sections), `t47-2.json` (91) and `t30-2.json` (26) are the
sections built again with this text; 90, 91 and 23 of them passed and are in `provenance/store`.
A quoted section's text begins with the heading the Act prints above its number where the Act's
XML has the heading beside the section in a wrapper of the two (`_heading_above`, the addendum);
`t29-2.json` is the 34 sections of Title 29 whose requests that changed, and all 34 passed.

**A section of a title enacted as positive law is read under its number in the Code** (ADR-0123,
amending ADR-0116). `_positive_law` in `provenance/collect.py` reads the Code site's
`GET /api/v1/titles` (`is_positive_law`, 27 of the 58 titles), and for a section of such a title
`collect` passes `_sources` the section's number. That number alone is looked for in a cited
provision longer than `STATUTE_CHARS`: the quoted `“§ 401.` of Pub. L. 104–331, § 2(a), for
3 U.S.C. 401, where the credit's `§ 2(a)` is the Act's section. For such a section
`_set_out_in(…, unquoted=True)` also reads a section that stands below the provision under a
title, chapter or other level of `ACT.structure` and nothing else (`_levels_above`): Pub. L.
94–553, title I, § 101, sets out title 17 without quotation, 73 sections in 189,152 characters,
and the packet of 17 U.S.C. 501 holds its section 501. A section of any other title is read as
before. 50 of the 287 attribution requests of `t1`, `t9`, `t4` and `t35` read differently with
this collector (1, 0, 18 and 31), and their layers stay as published. The prompts are unchanged.

**A quotation its `within` holds more than once is the one `within` ends with** (ADR-0124,
amending ADR-0101's form of an answer). `Segment.locate` in `provenance/packet.py` takes a
`quote` that occurs once in its segment or once in a `within` that occurs once, and, where
`within` holds `quote` more than once and ends with it, the end of `within`: `quote` “s” with
`within` “as the Register of Copyrights” is the last letter of “Copyrights” in 17 U.S.C.
109(b)(2)(B), where every run that occurs once holds a second “s”. A `within` that holds the
quote more than once and ends with other words is a fault. A review request shows such an entry
as `'s' (the occurrence that ends '…')`. The prompts are unchanged. 42 U.S.C. 203, held in
`held-1` for three such letters, passed its first review in `t42-ch6a-4`.

**Layers are built by `claude-opus-5-6` on the fourth prompts** (ADR-0129, amending ADR-0101 and
ADR-0108). `provenance.attribute.MODEL` is `claude-opus-5-6`, and the prompts are `attribute-4`,
`review-4` and `method-4`. `method-4` is `method-3` with **Settled points**: the words that stand
in both sides of a substitution keep their source, a number takes the smallest run of digits that
changed, a citation the editors rewrote is one run from its first word with an `orig` that begins
with the same word, a Code citation inside words an Act inserted is the editors', and a designator
an Act inserted is marked with its parentheses. `docs/verification/layer-models.json` is forty
built sections answered again by `claude-opus-5-6` on the requests of the earlier builds: 40 of
40 attributions passed the check at the first try, 37 passed their first review and 3 their
second, and 271,051 of 273,356 characters are as in the served layers (272,114 for the first
`claude-opus-5-5` answers). The layers built before stay as published. A worker's brief
(`provenance/session/`) has it open each file by the exact path its group file gives.

**A public law the Statutes at Large site does not hold is read from its Statute Compilation**
(ADR-0130, amending ADR-0101's collector). Where the site answers 404 for a cited provision of
`/us/pl/{c}/{n}` and `/us/sComp/{c}/{n}` names that law as its own and not loaded, `_compiled` in
`provenance/collect.py` reads the provision there the way a law is read. The text's kind is
`compiled`, its label ends "as compiled with amendments through Pub. L. 116–92", and a layer's
source has `text: "none"` where its only text is compiled. The law is named from the compilation's
first section (`_compilation`, also in `act_name`), and a law the site has no record of takes the
date the source credit prints for it (`_credit_date`). `/us/pl/99/499` is such a law: the 18
sections of 42 U.S.C. chapter 116 are its title III.

**The collector sends a token to a site that knows it** (ADR-0131). `LAYERS_API_TOKENS` is JSON,
a host to `{"token": …, "delay": …}`: `provenance.http.Fetcher` sends the token as a bearer token
to that host alone and waits `delay` seconds between requests to it in place of one second. A 401
or 403 from a host that was sent a token raises `FetchError` and is not cached. The Statutes at
Large site's entry for the collector is `uscode-layers` in its `api-tokens.json`.

**A long section is asked in parts and its answers are joined** (ADR-0132). A descriptor's
`parts` is the most words of text one request holds. `parts.split` in `provenance/parts.py` cuts
a section with more words between its provisions, and each part is a unit of the run, named
`t42-s402.p2of4` and reported as `42 U.S.C. 402, part 2`: its request has the line `PART 2 of 4`,
the part's segments under the ids they have in the whole section, the paragraphs of the
Amendments and References in Text notes whose opening words name its provisions (a paragraph
keeps its id, so the ids have gaps), and the statute texts those paragraphs cite, with every text
of the Act the credit names first. Provisions a paragraph redesignates are one provision under
either designation for that choice. The check of a part's answer takes the part's segments and
provisions alone. `parts.join` makes one answer of the parts' answers: parts that give the
section, or a provision divided among them, different sources are each returned with what the
others give, `H*` is the base most headings have from their own parts, and the section's layer is
built from the joined answer. A section passes when every part passed. A reader's finding is
keyed `"42 U.S.C. 1396a, part 1"`, and the descriptor of a held section has the same `parts`.
A section asked whole has the request it had. The prompts are unchanged. The 25 sections of
Title 42 over 12,000 words were built at `"parts": 6000` in a session on 2026-12-23: 117 parts,
of which 92 passed their first review, 23 their second, and 2 (42 U.S.C. 1396a, part 1, and
1396b, part 3) in `held-16` on a reader's findings. `docs/verification/layer-parts.json` has the
build by section and the trial on 42 U.S.C. 1758 and 1437d, where 123,190 of 123,254 characters
have the source they have in the layers built whole.

**The prompts are `attribute-5`, `review-5` and `method-5`** (ADR-0133, amending ADR-0129).
`method-5` is `method-4` with three sentences. Where the Code leaves out words of the Act and
puts none in their place, nothing is marked: "title 5" where the Act reads "title 5, United
States Code" is the Act's. A heading is the Act's when the Act carries it word for word, and a
heading that leaves out, adds or changes a word of the Act's heading, "the" among them, is the
editors'. A statute text whose label ends "the page as printed" is a whole page of the Statutes
at Large. The layers built before stay as published.

**A provision of an Act a law sets out is read from the page the credit cites** (ADR-0134,
amending ADR-0114 and ADR-0116). A reference such as `Pub. L. 106–398, § 1 [div. C, title XXXVI,
§ 3602]` names a provision of an Act that a section of the law enacts by reference
(`_set_out` in `provenance/collect.py`). The Statutes at Large site holds such a provision under
`/us/stat/114/1654A–1/…`, which no route serves, or under an address several provisions share.
Where the site's answer at the reference's target is not that provision (`_served_there`),
`_on_pages` reads the pages the credit prints after the reference (`_Credit.pages`), from the
last: the site's `/us/stat/114/1654a–495` lists the units on the page, and the text is the
section of the bracket's number from its mark (`SEC. 3602.`) to the next section's, read back at
most `PAGES_BACK` (3) pages and on at most `PAGES_READ` (6). The label ends `(114 Stat.
1654A–495)`. Where the bracket names no section or no page shows it, the text is the last
printed page, whole, and the label ends `the page as printed`. A note's reference to the same
provision takes the credit's pages. 165 sections of Titles 16, 25, 33, 43 and 54 have such a
reference in their credit. A reference the Code renumbers in brackets (`Pub. L. 102–488,
§ 2(4)[(3)]`) is read at the Act's own number, the one before the brackets (`_enacted_at`, the
addendum).

**The collector reads several sections at once** (ADR-0135, amending ADR-0105 and ADR-0131).
`collect`, `sizes` and `run` take `--at-once N`, default 1: `packets_for` in
`provenance/__main__.py` gives each section to one of N threads and returns the packets in the
order the set lists them. The threads share one `Fetcher` (`provenance/http.py`): requests to a
host start its pause apart whichever thread sends them, an address two threads ask for is
fetched once, and an answer is written beside its place in the cache and moved there. A run
that reads the cache alone reads one section at a time. The Statutes at Large site's entry for
this collector is `uscode-layers-2`, scale 50.

**A record in another volume than the credit cites is another law's** (ADR-0136, amending
ADR-0101's collector). `_another_law` in `provenance/collect.py` compares the volume of the
citation in the Statutes at Large site's record of a law (`72` in `72 Stat. 177`) with the
volumes of the pages the credit prints for the law. Where the credit prints a page and none is
in the record's volume, nothing is read from the record: the law has one statute text of kind
`none` that says so, the source's date is the credit's (`_credit_date`), and it has no `stat`,
`title` or `name`. It keeps its id, label and `href`. The site holds an Act of June 4, 1958, at
`/us/pl/85/177`, and the credits of 22 U.S.C. 2021 to 2026 cite Pub. L. 85–177 at 71 Stat. 453.
A law named in a note alone, and a record without a citation, are read as before.

**A section of an enacted title cited by a page is read at its own address** (ADR-0138, amending
ADR-0123). The credit of a section the enacting Act of its title set out cites that Act by a page
and no section: `Pub. L. 95–598, Nov. 6, 1978, 92 Stat. 2559` for 11 U.S.C. 303, `June 25, 1948,
ch. 645, 62 Stat. 756` for 18 U.S.C. 1111. For a section of a title enacted as positive law,
`_enacted_on_pages` in `provenance/collect.py` reads the Statutes at Large site's answer for each
page the credit cites for the section's own law and keeps the units on it that are sections and
stand under the title (a level `t11` in the address: `/us/pl/95/598/tI/s101/t11/ch3/schI/s303`).
The section is the one such unit with the Code's heading, compared by letters and digits alone,
and otherwise the one with the section's number in the Code or the number it was enacted under
(`_Credit.enacted_as`, from a credit such as `92 Stat. 2623, § 927; … renumbered § 930`). It is
read at its address, carried to `SECTION_CHARS`. The label is `Pub. L. 95–598, the section it
sets out as section 303`, and `…, the section it sets out under this section's heading, numbered
1916 in this text` for a section found by its heading under another number (28 U.S.C. 1917).
Where no cited page has one such unit, the site holds several sections under the address, the
law amended the section, or the title is not enacted as positive law, the page is read as
printed.
11 U.S.C. 303 has 5,376 characters of the 1978 Act and had the 3,316 on page 2559. The layers of
Titles 1, 3, 4, 5, 9 and 35 stay as published. The prompts are unchanged.

**A public law a credit prints as words is a source** (ADR-0139, amending ADR-0101's collector).
The credit of 5 U.S.C. 3108 is `(Pub. L. 89– 554, Sept. 6, 1966, 80 Stat. 416.)`, with a
reference for the page alone, and the credit of 8 U.S.C. 1104 prints `Pub. L. 87-510, § 4(a)(2)`
with no reference: the two such credits among the 51,006 of the Code at 119-154.
`_with_laws_in_words` in `provenance/collect.py` adds a reference to `/us/pl/{congress}/{number}`
for a public law the credit prints outside its references, with the words as printed as its
text, in the place the credit prints it, and `_sources` reads the credit from those references.
The prompts are unchanged.

**A section of an enacted title is read where the enacting Act holds it** (ADR-0142, amending
ADR-0123 and ADR-0138). The credits of Title 49 cite the provision that enacts a subtitle with a
page (`Pub. L. 103–272, § 1(e), July 5, 1994, 108 Stat. 863`; `Pub. L. 97–449, § 1(b)`), and the
Statutes at Large site holds that provision as one sentence or not at all. For the section's own
law in a title enacted as positive law, `_statute_text` in `provenance/collect.py` looks for the
section on the pages the credit cites (`_enacted_on_pages`) where the site answers the provision
by prefix, or holds it and its words print no section of that number (`_prints_section`). Where a
page lists no section under the title, the sections on it that stand under a chapter of the law
and under no section of it are the candidates (`_under_a_chapter`:
`/us/pl/103/272/stV/ptA/ch201/schI/s20101`). The credits of Title 46, subtitle II, cite Pub. L.
98–89 by a page whose answer lists no unit: where the law has at most `ENACTING` (6) sections and
nothing else, `_enacted_in_sections` reads the section from the one that sets it out (section 1,
which holds the subtitle as quoted text). `_set_out_in` finds a quoted section by the number its
`<num>` prints (`_printed_number`) and otherwise by that element's `value`: the site's XML of
Pub. L. 98–89, § 1, has another `value` than the printed number on 9 of 277 sections. Where the
site's text of a cited provision opens a quotation and does not close it (`_left_open`), the
section is read from the whole section of the Act that holds the provision (`_quoted_in_text`:
Pub. L. 111–207, § 3(a), for 46 U.S.C. 3507 and 3508). A section no cited page lists is read
from the words of a cited page, from its mark (`§ 20114.`) to the next section's mark or
chapter heading (`_printed_on_pages`: 49 U.S.C. 20114 on 108 Stat. 870). A later law that
restated the section and that the credit cites by a provision the site does not hold is read
on the pages the credit prints for that law (`law_pages`: Pub. L. 103–272, § 1(c), (e), for
49 U.S.C. 31501 to 31504). A section a law adds that the site holds beside the section that
adds it is read there (`_beside_its_provision`: `/us/pl/103/305/tII/s41311` beside `s205`), and
a section set out under a provision the site does not hold is read from the words of the Act's
section the site served (`_quoted_under`: Pub. L. 103–429, § 6(51)(A), for 49 U.S.C. 41312). A
provision the site holds whose words give the section's number is the text (`_names_section`).
The prompts are unchanged.

**A page says which sections have sources and how they are found** (ADR-0140, amending ADR-0102
and ADR-0103). `/app/sources` has a row for each title with its sections in force and the
number with sources; `/app/sources/{title}` lists a title's sections in force 200 to a page (`?show=with`,
`?show=without`, `?offset=`, `?page=`), and the citation of a section with sources opens it with
`?view=sources`. The counts are computed on request by `api/layers.py`:
`GET /api/v1/layers/{name}/coverage` and `/coverage/{title}?state=current|lapsed|none|without`
(`?limit=` at most 2,000) compare `Repository.title_sections(title_num)`, the sections of the
title's newest finished load with their content hashes, with `LayersRepository.available`,
`members(name)` and `state()`. A section in force (no status) is `current` (a live set holds a
layer for its content hash), `lapsed` (a live set names its identifier under another hash only)
or `none`. The first route's payload is cached at the corpus generation and the layers' state,
and both routes share a limiter of 120 and 10 a second. On the CI corpus Title 16 is 4,452 in
force, 3,744 `current`, 698 `lapsed` and 10 `none`: the store's layers of Title 16 were built at
119-154. The method is `frontend/src/data/sources-method.md`, rendered on `/app/sources`: what
is attributed and read, the steps, the rules of attribution (which guide chapter 11 held until
this ADR), the file and the reader's check, and the limitations. A change to a rule of
`provenance/prompts/method-N.md` is written there as well; no test compares the two. Guide
chapter 11 has no list of covered titles. **How the sources are found** in the Sources control's
panel links to `/app/sources#method`. The pages and the menu links are behind `SOURCES_ENABLED`.

**A section set out in another section's text is part of that section** (ADR-0137, amending
ADR-0005). 25 U.S.C. 5329(c) prints a model agreement whose "SECTION 1." the source marks up as a
`<section identifier="/us/usc/t25/s1">` inside section 5329, outside `<quotedContent>`: the one
such element in the Code at 119-154. `_is_real_section` in `ingest/base.py` takes a `<section>`
for a section of the Code only when no `<section>` and no `<quotedContent>` stands above it, and
`_collect_guids` records a guid inside a nested section under the provision that holds the
section. `sections_set_out(fragment)` lists the identifiers a section's text sets out. Before
this the loader stored the agreement as a second text of 25 U.S.C. 1 and section 5329 as
`<section …><section/><sourceCredit>…`, with no designator, heading or text, at every release
point of Title 25. `python -m ingest nested-sections [--title N]… [--dry-run]`
(`ingest/nested_sections.py`) reads the stored rows again: it finds the versions that hold an
emptied `<section/>`, reads the title's zip under `data/releases` for each release point that
maps one, stores and maps the file's text, writes each section's place in reading order and
`sections_loaded` as the file gives them, deletes the versions no release point maps, and writes
the sections' search documents and version-change rows. A release point with no file on disk, or
assembled by `sections-update`, is left and the command exits 3. `deploy/deploy-on-box.sh` runs
it once for Title 25 (`--title 25`), never fatal, under `timeout 1800`, and records it in
`$DATA_ROOT/nested-sections.done`; it ran on the box on 2026-12-24 (`docs/deploy-status.md`). Whether
another title held such a section before release point 119-99 is not measured. The reader is unchanged: `render()` writes
the nested section as a provision and the text stream holds its words (21,147 code units for
25 U.S.C. 5329). `tests/fixtures/usc25_slice.xml` is 25 U.S.C. 1 and 5329 at 119-102not101.

**A section's amendments are counted from its source credit** (ADR-0125).
`scripts/amendment_counts.py` reads title files through the parsers and `apparatus()` and calls
no model. A credit's citations are the parts a semicolon separates. The section came from the
first Act of the first citation and from each further Act of that citation that follows "as
added" or does not follow "amended"; every other Act the credit cites is an amending Act,
counted once. Reorganization plans, executive orders, proclamations and resolutions of one House
are counted apart as other instruments, and `changes_noted` is the paragraphs of the Amendments
notes. A row has `citation`, `identifier`, `heading`, `status`, `enacted`, `amending_acts`,
`other_instruments`, `last_amended` and `changes_noted`; `--layers provenance/store` adds
`layer` (the set that holds a sources layer for the section's `content_hash`) and `acts_in_text`
(the sources of that layer's `amendment` spans). With no path it writes
`docs/verification/amendment-counts.json` from the fixtures, which
`tests/test_amendment_counts.py` holds current. `docs/verification/amendment-counts-119-154.json`
is the Code at 119-154 from OLRC's `xml_uscAll@119-154.zip`: 60,492 sections, 51,019 with a
credit, 25,679 with an amending Act, 93,348 amending Acts in all; 5 U.S.C. 5315 has 180, the
most, and 29 U.S.C. 206 has 14. For 10,879 of the 10,881 sections whose version has a layer in
`provenance/store`, the program's Acts are the layer's sources with `in_credit`.

**A law's `title` in a layer is the short title the law gives itself** (ADR-0117, amending
ADR-0101). The Statutes at Large site lists the short titles a law's file marks, at most eight, in
the order of its text; the first is a part's in an omnibus law (`Child Pornography Prevention Act
of 1996` for Pub. L. 104–208) and some carry the words after the name (`Rehabilitation Act of
1973”:`). `_act_name` in `provenance/collect.py` reads `Source.name` from a sentence `_DECLARES`
matches (`This Act may be cited as`, `That this Act`, `This joint resolution`, `shall be known
as`) in the law's first section, where the sentence begins within `NAME_OPENS` (300) characters
or its name ends the section, and otherwise in the law's last section, where its name ends the
section. `_end_section` finds the two from the site's `children` lists, at most `NAME_DEPTH` (4)
levels down, and enters no division. The name is the listed title the sentence gives, and
otherwise the words between its double quotation marks (`Pension Protection Act of 2006`, which
the site does not list for Pub. L. 109–280). A law with no name has no `title` in a layer, and
its card shows the citation, date and page. `Source.title` is still the first listed title and a
request prints it, so requests and stored answers are unchanged. `python -m provenance names
[--set ID] [--offline] [--write]` gives the laws in a store's layers the names read now, writes
the sets that change with their reports, records each manifest in its descriptor and deletes the
objects no manifest names (`publish.prune`). Of the 693 laws that had a title in
`provenance/store`, 549 keep it, 66 have another and 78 have none; 981 of 3,508 layers in 16 of
the 19 sets were written again on 2026-12-07.

**A title enacted as positive law carries an asterisk** (ADR-0118). `TitleList.astro` on the
front page puts an `aria-hidden` `*` and the visually hidden words "(enacted as positive law)" after
a marked title's number, and uscode.house.gov's legend between the list's heading and the list when
a title in it is marked; `/app/design` renders it with specimen titles 0 and 0a. The flag is
`titles.is_positive_law`, which `load_release` now takes from a title's newest file, and
`python -m ingest positive-law` reads again from each title's newest file on every deploy. CI's
Title 16 is not positive law, so the mark is checked on `/app/design`.

**A redline is capped, memoised, and built ahead of time for large sections** (ADR-0120).
`DiffSource` in `frontend/src/lib/diffstore.ts` answers `/app/diff` and the windowed
`/app/versions` from a memo keyed on the two texts' `content_hash`es (`USC_DIFF_MEMO_CHARS`,
default 32,000,000), then from `DIFFS_DIR` (`{dir}/v1/{aa}/{from}.{to}.json.gz`, `usc-diff/1`),
and computes on the request only when the two texts' XML together is at most
`USC_DIFF_INLINE_MAX` (default 600,000; the source redline half that). Over it, the page says the
comparison has not been prepared and links the history, the two texts and the API's JSON.
`src/cli/precompute-diffs.ts` (`npm run build:cli` → `dist/cli/precompute-diffs.mjs`) writes the
store for each text against the one before it and Compare with…'s pair; `deploy/diffs-build.sh`
runs it on the box (default Title 42), daily at 08:13 UTC from cron.

**Live state and what is still owed are in
[docs/deploy-status.md](docs/deploy-status.md)** — read that before touching the deployment.

**The search ranking is measured rather than asserted** (ADR-0049). `docs/verification/search-judgements.json`
is 37 drafter queries and 529 graded documents, pooled from every candidate profile before grading;
`uv run python scripts/search_eval.py score` writes `docs/verification/search-relevance.json`.
nDCG@10 went **0.6894 → 0.7159** and recall@10 **0.7672 → 0.8016**. The old heading weight was
**4, not the 2 its own query said** — a deprecated index-time `boost: 2.0` in the mapping multiplies
with the query-time weight rather than replacing it. The query gains six scopes — `heading:`,
`title:`, `chapter:`, `status:`, `release:`, `date:` — **lifted out before the cluster sees them**,
since `query_string` (the parser that understands them natively) throws on malformed input and
ADR-0031 refused that. Facets **edit the query** rather than sitting beside it, so a filtered search
is citable by its URL alone; `?sort=` offers relevance, citation order and most-recently-amended.
The `all-versions` profile **scored highest and was declined** — it changes what a result is — so
the default still reads the text in force and reports the rest as "also matched in N earlier
versions". Two counting defects fixed: `hits.total` was capped at OpenSearch's default 10,000, and
under collapse it counted versions while the page listed sections. **The mapping is not additive, so
the deploy rebuilds the index itself** (ADR-0051): `SECTIONS_INDEX`/`STRUCTURE_INDEX` are now
**aliases** over a physical index named for its mapping's fingerprint, `reindex_search --if-changed`
rebuilds only what drifted and **builds beside the live index rather than over it**, and
`deploy-on-box.sh` runs it. The failure this prevents is silent: a field the new code queries and
the old index lacks is *absent, not broken*, so `title:16` returns an empty page that looks exactly
like a title with nothing in it.
**The chapter rail is pinned and scrolls on its own** (ADR-0050, reversing ADR-0043's standing
decision): bounding the height is the half the first attempt was missing.

**The menu refinement is three quarters done** (`docs/menu-refinement-spec.md`). The header is four
items with two `<details>` dropdowns and the first script the chrome has carried (ADR-0061); the one
search box is also a ⌘K command palette (ADR-0062); the footer's nine links are four labelled groups
(ADR-0063). `--sticky-h` drops with the header — 23rem → 18rem in the 40–64em band, 19rem → 15rem
above it, each measured against a stack of 225px and 168px. **B9 — the mobile chrome — landed as
ADR-0064**, described above, which completes the spec.

**More's links are in four sub-menus, and the header holds every footer link** (ADR-0115, amending
ADR-0061 and ADR-0064). Reference, Help, Developers and Site are `<details class="navsub"
data-navmenu>` in More's panel, closed until activated and in the panel's flow at every width;
Display and Accounts stay rows of the panel. `SiteHeader`'s script covers them through
`data-navmenu`: one sub-menu open at a time, Escape closes the sub-menu before More. The sheet
below 64em lists the four summaries. `chrome.spec.ts` asserts every `.footnav` href is in
`.usa-nav__primary`. The accessibility matrix gains no state: `more-menu-open` opens
Developers and `menus-open` opens Reference.

**Workstream B is complete.** B5, B6 and B11 landed together (ADR-0065, ADR-0066); state and
standing decisions are in `claude-code/WORKSTREAM-B-STATE.md`.

**The classification tables are built** (`docs/classification-spec.md`, ADR-0067).
OLRC's tables record which provision of which Public Law was classified to which Code section.
Waves 1, 2 and 3 are **merged** (PRs #44, #45, #46) — the parser, the four tables
(`classification_files`, `classification_entries`, `ecct_entries`,
`classification_source_checks`, migrations `3c8d9ab6d527` and `0044883c483c`), the fetch, the
loader, the poll, the `classification` / `classification-check` subcommands, the storage protocol,
eight API routes under `/api/v1/classifications` and three reader routes under
`/app/classification`. **Wave 4 is PR #47** on `c5-classification-chrome`: the chrome links, guide
chapter 10, the `/app/design` specimens, `docs/ia-map.md`'s three rows and the `update-corpus.sh`
poll wiring.
**The whole corpus is loaded from the live source in both places** — the development box and the
deployed one: **144,837 rows across 31 Public Law order tables plus 21 ECCT rows, 33 documents, 0
failed, ~110 seconds from cold** (`docs/verification/classification-*.json`, one artifact per
document). The deployed box holds those rows and answers 404 for every route that would show them
until the next deploy carries Wave 3's reader (`docs/deploy-status.md`). **The first full-corpus parse found four
defects in the 28 vintages Wave 1 never measured** — a Sec. column one character left of its own
header in two files, a Stat. page numbered with a letter (`113 Stat. 1501A-594`), a row OLRC has
corrected carrying an asterisk that shifts every later column, and a page butted straight against
its Sec. designator — all fixed, and the reason a boundary is now checked against the file's own
rows rather than trusted from the header alone (ADR-0067's addendum). **The lookup is
table-scopable (ADR-0068)**: `suggest` takes `congress`+`session`, under which a bare law number
means a law of that congress and a citation's first answer counts that section's rows in the scoped
table; each session page carries the box scoped to itself (finding a row there was otherwise up to
118 page turns), and the index's box offers the scope as a `<select>` (`?scope=118-2`).
**Every table of rows sorts both ways and pages by number (ADR-0071)**: one vocabulary —
`pl`, `pl-desc`, `code`, `code-desc` — on every classification listing route and reported in every
response, with two defaults (a session page is the document as published, a by-code view is a
history) each omitted from its own URL, so every URL that worked before still names the same view. A
descending order is the ascending list **reversed** rather than a second comparator, because these
rows have ties. The sort bar's option in force is a link that reverses it and the headings of the
**U.S. Code** and **Pub. L.** columns are the same control (`aria-sort`); the other three hold the
source's own notation and order nothing. `Pager.astro` is one control for every paged list —
search results and both classification views — with page N of M, the two ends always reachable, a
window of two either side and a **Go to page** form where the numbers cannot reach every page, which
is why **`?page=` exists beside `?offset=`** (`?offset=` stays canonical and wins). The arithmetic is
`lib/pager.ts` and is tested in Vitest at the corpus's own sizes, because **the CI fixture corpus's
largest classification table is 84 rows** — two pages — and no browser test can reach a window, a gap
or a jump box; `/app/design` renders a 235-page specimen so the axe matrix and `make shots` can. Two
traps, both ADR-0042's shape: **`:root[data-theme="dark"] a` is 0-2-1** and beat
`.sortbar__option--on`'s single class the moment that option became a link, painting the pill's text
in the dark link blue on a light blue fill; and **USWDS paints `th[aria-sort]` a fixed `#97d4ea`**,
applying it to `aria-sort="none"` as well, in the light theme only. A third is left open:
**`a { color: var(--link) }` is declared inside the dark block alone**, so an ordinary link in the
light theme is the browser's `#0000EE` outside the statutory text.

**A title is a query and a section's public laws are always an offer (ADR-0070)**: `15 usc` and
`title 15` — `citeparse`'s `kind="title"`, which the endpoint used to drop — lead to every row
classified to that title (`/app/classification?title=15`, over the new
`GET /api/v1/classifications/code/{title_num}` and `entries_for_title`), led by the rows in the
scoped table where there is a scope; and a citation offers the section's notes *and* the rows the
tables hold against it whenever either the section or a row exists, since the empty answer is the
one a provision last amended before 1996 has. Both by-code views say the tables begin at the 104th
Congress, and the section view links the notes at `#section-notes` — resolved through
`/api/v1/citation`, because an identifier assembled from the table's hyphen 404s for the 3,398 the
corpus spells with an EN DASH. **Choosing a table loads it, and the box on a table filters it (ADR-0072,
amending ADR-0068)**: the index's `<select>` is a chooser rather than a suggest scope — `?scope=`
is a 302 to that table carrying whatever is typed — and a `?q=` submitted on a session page that
names rows in a table is applied as a filter rather than listed above it
(`classificationTableFilterHref`; the three kinds that do not name rows in a table are still
listed). The U.S. Code column previews on hover, which is why both routes' JS budget went
24,000 → 36,000. Two traps: **a GET form posts its own fields and nothing else**, so `?sort=code`
was dropped on every submission until the order became a hidden field; and **Firefox fires
`change` on every arrow key in a `<select>`**, so the chooser submits for a pointer only and the
keyboard commits with `Enter`. Sizes: **title 10 carries 23,093 of the 144,837 rows, title 42
19,476, title 15 4,495**, against a longest section history of 412. What remains unbuilt by choice:
a section page shows no classification rows, so the link runs one way; and the poll cannot see a
change to the ECCT alone. (The title view's `sort=code` is built — ADR-0071.)

**Every version transition is classified and attributed** (`docs/version-semantics-spec.md`,
ADR-0074). `section_version_changes` holds one row per version group — `initial` / `text` / `notes`
/ `structure`, from whitespace-insensitive hashes of the reading text and the notes — and
`section_version_change_laws` the Public Laws the classification tables classify to the section
within the transition's window, computed as the delta of incorporated-law sets honoring
`excluded_laws`. The full local corpus is back-filled: **489,738 change rows over 423,800
transitions in 7m50s — 75.1% structure / 17.1% notes / 7.8% text, text 49.2% classified, 30,250 law
rows** (`docs/verification/version-changes.json`), every share within 2.5 points of the spec's
600-section sample. `concurrent` fired on 77,596 transitions corpus-wide (18.3%) — recurring content,
ADR-0074's recorded cost, not the ~160 ADR-0021 pairs. `load_release` keeps the rows current;
`deploy/update-corpus.sh` runs `version-changes` after a load that loaded something **or on a
`--force` sweep**, and `--reattribute` after a classification load that actually changed a table;
the deployed box is back-filled too — 2026-09-01, 1,295s, and every leaf of its own report matches
the development corpus's but `generated_at` (`docs/deploy-status.md`).
`SectionVersionInfo` and `VersionOut` carry the annotations additively — `change_kind`,
`text_changed`, `notes_changed`, `status_changed`, `concurrent`, `attribution` and a `laws` list,
all `None`/empty on a corpus with no change rows — and `versions()` orders groups by the earliest
*mapped* release rather than `first_release_id` (ADR-0066). **`/app/versions` is two views of one
document** (ADR-0075): every entry is in the DOM with `data-change-kind`, `?view=all` sets
`data-view` on the list root and CSS hides the `notes` and `structure` entries in the default view,
so the full history costs one line of chrome and no script. A text entry attributed `classified`
carries its `Pub. L. 119–102` chips (EN DASH); an unattributed one says no classifying statute is
recorded; a corpus with no change rows renders the all view and says the kinds are not computed.
`previousChangedRelease` — the section header's "Compare with…" default — walks back past the
notes-only and metadata-only groups, and falls back to its old answer without annotations. All four
phases are merged (V1 #61, V2 #62, V4 #63, V3 #64, hardening #65).

**Next: (1) Day 7 hardening — part of it landed as ADR-0073 under an outage, and what it did not
cover is the load test below; (2) `docs/verification/loadtest.json` has never been regenerated
against the deployed box and is now stale for `/app/diff` three times over — ADR-0026 moved the
reader off the endpoint, ADR-0066 made the endpoint 150-2,000x cheaper, and the reader's own limiter
changed — and it now also predates ADR-0073's pool, concurrency cap and proxy timeouts, which are
exactly what a load test would measure; (3) the remaining accessibility work: the rest of A4 and a first recorded run of A9's protocol.**

Open debts: **the source's `indentUp0/1/2/3`, `indentDown1/2`, `indentTo54pts`,
`indentTo65ptsHang`, `indent0And43pts` and `rightIndent1` classes are styled by nothing** — 8,733
occurrences across the committed samples, all inside notes and tables. `[class*="indent"]` used to
give each of them exactly one step, which was wrong for all of them; naming the levels leaves them
unstyled rather than wrongly styled (ADR-0054's recorded cost), and reading them properly is its own
task. **A headed level still breaks after its heading** — `(a) In general` then the text below,
where the printed Code runs the two together: USLM 1.x writes no separator and 2.x writes
`<inline class="noSmallCaps">.—</inline>` inside the heading, so running them in needs the renderer
to tell those cases apart. **`j` is previous and `k` is next**, which is the reverse of the
convention every reader who knows those keys has; it is what the guide documents and
`guide.spec.ts` asserts, and ADR-0055 left it rather than flipping a documented binding unasked.
**`/app/settings` is reachable from no rendered page** — `AuthNav` is its only linker and
`SiteHeader` does not render `AuthNav` while accounts are off (ADR-0034), so guide chapter 06's prose
link is the only way in (`docs/ia-map.md`); **the reader's own measured WCAG 2.1 AA failures are cleared** (ADR-0039, ADR-0042) —
`docs/verification/a11y.json` is **8 route/rule pairs over 2,952 nodes**, down from 41 pairs, and
every one that remains is `docs/a11y/known-violations.json`'s: the vendored Swagger UI / ReDoc bundles
(ADR-0032, owned as published exceptions), two scrollable regions with no keyboard route in, and
`html-has-lang` on `/docs` and `/redoc`, which is ours — the shells come from `main.py` — all owned by
A4 or A10. **The gate is weaker than specified**: A1 asked that serious/critical fail regardless of the
known list, which would have landed the harness red, so `waiveSeverity` lets a dated, owner-signed line
through — recorded as ADR-0039's cost. **No run of `docs/a11y/manual-protocol.md` is recorded** (task A9), so
the half of WCAG 2.2 AA axe cannot see is unmeasured; the conformance statement is `/app/accessibility`
(task A10), which says partially conformant. **the rate limiters are per-process state**, honest for ADR-0020's single box and wrong for a second instance (ADR-0029's recorded cost); **the CSP carries `script-src 'unsafe-inline'`** until the islands get nonces through the new Astro middleware (ADR-0030's recorded cost); **no email verification and no password reset — accounts are throwaway until email exists, decided and recorded in ADR-0019** rather than left as a gap; `docs/verification/loadtest.json` has never been regenerated against the deployed site, and it now also predates ADR-0037's `Disallow: /`, so any future run measures a site nothing is crawling (`docs/deploy-status.md`); **nothing in this deployment can verify its own S3 retention rules** — the `usc/db/` lifecycle rules exist (created in the console 2026-08-03; the dump itself is no longer nightly, it runs from `update-corpus.sh` gated on `load-all` having actually loaded something), but `s3:GetLifecycleConfiguration` is denied to every credential here, so that is the one claim in `docs/deploy-status.md` resting on a console screenshot rather than a re-runnable command. `deploy/mirror-lifecycle.sh` is the reproducible version and needs a temporary grant (`deploy/mirror-lifecycle-bootstrap-policy.json`) to run; the box deliberately cannot do any of it, since the instance role has `s3:PutObject` on `usc/*` and no `s3:DeleteObject`; **appendix titles are unreachable by citation** — `5 U.S.C. App. 3` parses to `/us/usc/t5a/s3` and OLRC publishes nothing there (0 of 461 appendix sections use the flat form; they are `/us/usc/t5a/pl/92/463/s1` or `/us/usc/t50a/act/1917-05-18/ch15/s212`), so the API explains rather than 404s; the preview endpoint is unauthenticated and fans out per hovered citation — **now rate-limited in `frontend/src/middleware.ts` (ADR-0029)**, still unauthenticated, though a 429 now degrades to a visible "Preview unavailable" card with the citation rather than nothing (ADR-0041); **the reader's redline drops `<ref>` links and cannot see a whitespace-only change** (ADR-0026's named costs); **the deployed search index is complete — 489,578 documents, 65,929 current and 423,649 superseded (`docs/deploy-status.md`, built 2026-08-02), so `?release=` search does reach back through superseded text**; a *local* index is whatever you last built (`python -m ingest.reindex_search --recreate` for the 66k current-text index the default query reads, `--all-versions` additively for the 490k superseded ones), and the response names the release it searched, so which one you got is visible. `/app/search/syntax` claimed the current-text-only limit for a fortnight after it stopped being true, which is what ADR-0038 exists to prevent; the search endpoint is unauthenticated — **now throttled and input-bounded (ADR-0029)**; **a section the source publishes twice under one identifier at one release (ADR-0021) shares an OpenSearch `_id`**, so the index keeps one of the two — measured at **160 (identifier, release) pairs across 49 identifiers in 14 titles**, and now flagged on the document and said on the result row (ADR-0049); **a rebuild concurrent with a corpus load is unguarded** — an incremental load during an ADR-0051 rebuild writes through the alias to the outgoing index and those writes are lost at promotion; the poll is daily and a deploy is minutes, and the fix is a lock nobody has written; **`?sort=citation` puts every chapter and subchapter heading of a title ahead of every section of it** rather than each before the sections it contains, because structure nodes have no `seq_in_title` (ADR-0049's named cost, said in the guide); **the ranking cannot favour a provision whose heading does not carry the words** — FOIA is `Public information; agency rules, opinions, orders, records, and proceedings`, and every one of the six worst-scoring judgement queries is that shape; the diff endpoint is CPU-bound — ~0.45 rps at any concurrency, failing entirely past ~10 concurrent — and is **now rate-limited (ADR-0029, the tightest budget in the project)**, so it sheds with 429 + `Retry-After` rather than collapsing; `docs/verification/loadtest.json` predates that and has not been regenerated; **~half the API diff's cost is `@id` churn rather than legal change** — diffing the guid-stripped text is 2,220 ms → 1,172 ms and 51 → 20 ops; the *reader* no longer pays it (ADR-0026 moved the reader to a text redline), the endpoint still does, and `docs/verification/loadtest.json` is stale for `/app/diff` as a result; **accounts and bulk downloads are switched off in the reader but their API routes are untouched** — ADR-0034 is a UI decision, so `POST /api/v1/auth/signup` still works for a direct caller; **the copy column adds ~100 tab stops to a long section** and its copied text drops notes and `sourceCredit` (ADR-0033's named costs); **link mode has no plain-text fallback** — if the `ClipboardItem` write throws (older Firefox, plain HTTP on a non-localhost host) the reader is told "Could not copy" and gets nothing, where the bare URL would still be useful (BUILDLOG 034, raised and left unchanged); **the labels batching has no end-to-end test** because CI's fixture corpus tops out at 75 cross references (16 U.S.C. § 1801) against a bound of 100, so an e2e assertion would pass with or without the fix — real cover needs a denser fixture title in `make ci-data` (BUILDLOG 034); **2.4 MB of vendored Swagger UI / ReDoc is committed**, so a security fix in either arrives only when someone bumps `static/apidocs/MANIFEST.json` (ADR-0032's named cost); **HEAD is 405 on every `/api/v1` route** (FastAPI registers GET alone), which matters once a CDN or uptime monitor is in front; `purge_login_failures` is now on a weekly cron on the deployed box but nothing calls it in dev; **the general `/api/v1/watchlists` multi-list CRUD has no frontend UI** (only the default-list convenience endpoints the reader uses are wired to a page); a deduped fragment carries the guids of the release its text first appeared at (ADR-0007's recorded cost); `structure_nodes` is unversioned — one row per node, holding **the newest loaded release's view**; `first_release_id`/`last_release_id` bound its life, and both those and the descriptive fields are gated on `seq`, so load order doesn't decide the answer (an older load silently relabelled a `reserved` subchapter `repealed` before that gate existed). Per-release structural history is still owed; **the source sometimes publishes several elements under one `@identifier` at one release point — the reader shows every occurrence with a note rather than picking one (ADR-0021), and `sections_loaded` therefore exceeds `section_release_map` on six title-releases**; `Uslm2Parser` has no table/indent handling (Day 7); `make verify` is real (ADR-0014) and `--deep` has now been run over the whole corpus — **3,153 of 3,153 title-versions independently recounted from source, 0 source mismatches, 0 incomplete loads** (`docs/verification/database.json`); the six count mismatches it reports are the source publishing several elements under one `@identifier` (ADR-0021), left reported rather than smoothed away. **Test speed rule:** default `make test` never parses the 32 MB usc16.xml — unit tests use `tests/fixtures/usc16_slice.xml` (regenerate with `make fixtures`); full-sample tests are `@pytest.mark.slow`, run by `make test-slow`. API integration tests need a loaded database (`make dev-data`) and skip without one.

## Architecture rules (PLAN §2)

1. **API and UI talk only to the `Repository` interface** (`storage/repository.py`) —
   `resolve_release(...)`, `get_section(identifier, release)`, `get_toc(...)`, `resolve_id(...)`,
   `neighbors(...)`, `versions(...)`, `list_releases(...)`. Postgres is implementation v1
   (`storage/postgres.py`, the only SQL in the project); XCiteDB becomes a second implementation
   with no API/UI changes. **No raw SQL in API handlers**, and nothing version-resolution-related
   outside the Repository. `api/` holds no database session either — `storage.get_repository` is
   the FastAPI dependency. `tests/test_architecture.py` enforces all of this; ingest is
   deliberately on the other side of the boundary and writes `db/` models directly.
2. **The ingest layer is schema-plural.** A `UslmParser` protocol with `Uslm1Parser` and
   `Uslm2Parser`, selected by `detect_uslm_version(file)` — **the root namespace URI decides**
   (`xml.house.gov/schemas/uslm/1.0` → 1.x, `schemas.gpo.gov/xml/uslm` → 2.x); `xsi:schemaLocation`
   only labels the point version (ADR-0004). Both emit the same normalized `SectionRecord`
   (identifier, guid, temporalId, num, heading, status, seq, raw XML fragment, source credit,
   notes, guid_refs, ancestors). **Never hard-code USLM element paths outside a parser
   implementation** — `StreamingSectionParser` shares the traversal but knows no element names of
   its own; each parser supplies an `ElementNames` vocabulary. Downstream layers are
   schema-agnostic; `schema_version` rides along so original XML is always returnable verbatim.
3. **Sections are the storage atom** (ADR-0001). Sub-section provisions (`/c/5`) are extracted from
   the section XML at request time via lxml XPath on `@identifier`, returning the whole section with
   the target anchored/highlighted — the reader always keeps context.
4. **Layout:** `ingest/` (fetch RPs, parse USLM, split into sections) → `storage/` (Postgres +
   repository interface) ← `api/` (FastAPI resolver, auth, watchlist) ← `frontend/` (the Astro
   reader, over HTTP only). Top-level `main.py` composes the app, `params.py` holds what the
   surfaces share, `citation.py` is the redirector.
5. **Reader and API separated; the citation URL redirects (ADR-0010, amends ADR-0009 — done,
   BUILDLOG 014).** Reader at `/app/us/usc/…` (always HTML, no negotiation), API at
   `/api/v1/us/usc/…` (JSON default, `?format=xml` verbatim; no Jinja imports under `api/`), and
   the bare citation URL `/us/usc/…` a thin redirector — 307 to `/app` for HTML-winning `Accept:`,
   307 to `/api/v1` otherwise, `?format=` wins, `Vary: Accept`, query string copied through
   verbatim. The app is assembled in top-level **`main.py`** (`uvicorn main:app`), the only module
   that imports both surfaces; the HTTP helpers they share — `?release`/`?date`/`?format`, release
   resolution, `Accept:` parsing — live in top-level **`params.py`**, and the redirector in
   **`citation.py`**. `tests/test_architecture.py` enforces it: **no Python module imports a
   template engine**, which is the strongest form of the rule and true since the Jinja reader
   retired. The reader is Astro 5 + TypeScript + USWDS in `frontend/` (ADR-0011, accepted),
   consuming `/api/v1` over HTTP and nothing else; one Caddy (`deploy/Caddyfile`) owns :8000 and
   routes `/app/*` to it, everything else to FastAPI on :8001 (ADR-0015). Every reader href goes
   through `frontend/src/lib/url.ts` — `/app` is spelled out once. Presentation — the sole place
   outside the parsers allowed to know USLM element names — is `frontend/src/lib/uslm.ts`.

## Identifier semantics (PLAN §1, ADR-0003) — the thing most likely to be gotten wrong

| Attribute | Meaning | Use for |
|---|---|---|
| `@identifier` | Logical path `/us/usc/t16/s45f/c/5`. **Cross-release identity.** Stable across RPs *unless renumbered*. | Primary key for the URL scheme; joining a provision to itself over time |
| `@id` (guid) | `id0b32dff7-810c-11f1-…`. **Pins (provision, release point)** — regenerated at every RP *by design*, and that pair is globally unique. | Global `guid_map` index; `?id=` lookup needs no release param; stable "this exact text at this exact time" citation |
| `@temporalId` | `s1201_a_1_A`. **Not guaranteed unique.** | Display only — never a key |
| `@status` | `repealed` / `omitted` / `transferred` / `reserved` | Must stay retrievable and badged in UI |

A guid is never a cross-release identity — that is `@identifier`'s job, and only its job.

## Gotchas (PLAN §9) — encoded here because each one has already bitten someone

1. **Guids regenerate per RP by design.** Version pin, never cross-release identity. **This
   defeats naive content dedupe** — an untouched section's raw XML differs at every RP, so
   hashing it collapses nothing (measured: 0 of 5,095 Title 16 sections identical between
   119-99 and 119-102not101; 5,093 identical once `@id` was stripped). Hash
   `SectionRecord.content_key`, never `.xml` (ADR-0007).
2. **Dual schemas** — no USLM 1.x paths outside `Uslm1Parser` (see architecture rule 2).
3. **Renumbering/transfers break `@identifier` continuity.** Track `status="transferred"`; consider a
   redirects table. An identifier can vanish at an RP *without* being repealed.
4. **RP labels do not sort lexically.** Parse into (congress, law_num, excluded_laws[], update_num)
   plus a global `seq` taken from the inventory page's order. Skip labels compound
   (`277not255not268`), and 17 of the 385 published RPs carry a `u1` update suffix (`118-22u1`) —
   `118-22` is a *different* release point with different files.
5. **"not" laws vs `?date`.** At RP `119-102not101` the text is *not* fully current through
   07/12/2026. The UI must surface the exception, not just the date.
6. **Title 42 is huge** (multiples of Title 16). Parsers must stream — `iterparse` + element
   clearing, never whole trees. Batch DB writes.
7. **Appendix titles** (`05a`, `11a`, `18a`, `28a`, `50a`) are separate files with looser structure —
   treat as distinct titles.
8. **Early RPs (2013–2015)** came from an older USLM 1.0 converter; expect attribute drift. Validate
   ingest counts per title per RP.
9. **Repealed/omitted sections keep their place in reading order** — present in prev/next, badged.
10. **Every RP republishes all titles** but few changed — dedupe by content hash or storage explodes
    (~300 RPs × ~1 GB). `titlesAffected` from the RP inventory drives ingest; hashing verifies.
    The flip side is a *retrieval* rule: a request for an RP that was never ingested is answerable
    from the newest ingested RP at or before it, because the title didn't change in between. The
    Repository does that and reports it as `served_from` — answer, but never silently.
11. **XCiteDB is the near future,** not "someday" — respect rule 1 strictly.
12. **`<section>` inside `<quotedContent>` is not a section** — it is statutory text quoted by an
    amending act, carries no `@identifier`/`@id`, and must never be stored or counted (ADR-0005).
    Counting `<section>` elements naively inflates Title 16 by 298. Related: skipping such an
    element must not *remove* it — it is part of the enclosing section's verbatim XML. The same
    holds for a `<section>` inside another `<section>`, which carries an `@identifier` and an
    `@id`: the "SECTION 1." of the model agreement in 25 U.S.C. 5329 is `/us/usc/t25/s1` in the
    source and is part of section 5329 (ADR-0137).
13. **`@status` is not section-only and not a closed set.** Title 16's one `reserved` is on a
    `<subchapter>`; USLM 2.x Title 49 uses `renumbered`. Never model status as an enum.
14. **USLM 1.0.15 emits no `@temporalId` at all** — zero in a 32 MB title. Display-only field;
    do not build anything that assumes it is present. It also emits no `<dc:title>`, so a title's
    real name (`CONSERVATION`) comes from the root structural element, not `<meta>`.
15. **Facts that can change while the text does not** — reading order, parent chapter — belong on
    `section_release_map`, never on the content-deduped `section_versions` row (ADR-0008).
16. **A title number is a string; never `ORDER BY` one.** `5a` is a title and `5` is a different
    one, so `Title.num` cannot be an integer — and sorting it as text gives
    `1, 10, 11, 11a, 12, … 2, 20`, which is what the front page listed for eight sessions. Sort
    through `storage.postgres.title_sort_key` (`'5a'` → `(5, 'a')`), which is also the documented
    contract on `Repository.list_titles` (ADR-0025). Do **not** reach for `_padded()` instead: that
    is OLRC's file-naming form (`05`, `18a`) for matching `titles_affected`, and it is still a
    string comparison — one that merely happens to work below title 100.

17. **OLRC writes section numbers with an EN DASH, not a hyphen.** `/us/usc/t16/s45a–1` is
    U+2013, and **5,697 of the corpus's 65,938 sections contain one while not a single section
    contains `-`**. No keyboard has that key, so anything matching user input against an
    identifier must try both (`citeparse.ParsedCitation.section_variants`). Worse, a raw en dash
    in an HTTP header **throws** — a header value is a ByteString — so every URL built for a
    redirect must be percent-encoded (`frontend/src/lib/url.ts`). Both failures were live.

## Fixtures

- `samples/uslm1/usc16.xml` — USLM 1.0.15, 32 MB. Primary parser fixture.
- `samples/uslm2/USLM2/` — USLM 2.x: `usc16.xml` (cross-schema parity), `usc49.xml` (heaviest
  table/layout markup), `usc01.xml` (253 K, fast iteration). Trimmed from OLRC's full 57-title,
  594 MB [sample zip](https://uscode.house.gov/currency/uscinuslmv2samples.zip) — re-download it if
  another title is needed.
- `tests/fixtures/usc16_slice.xml` — 878 KB verbatim slice of usc16.xml (ch.1 subchapters I–VI
  through §45f, plus schXIII for quoted sections and schXCVII for `reserved`). Every unit test runs
  against this. Regenerate with `make fixtures` (`scripts/extract_fixture.py`).
- `tests/fixtures/usc25_slice.xml` — 60 KB: 25 U.S.C. 1 and 5329 at 119-102not101, verbatim, with
  the levels above them. Section 5329 sets out a `<section>` of its own (ADR-0137). Regenerate
  with `uv run python scripts/extract_fixture.py --title25 PATH/usc25.xml`; the Title 25 file is
  not in `samples/`.
- Known-good assertion: `id0b32dff7-810c-11f1-b7ce-bdea3d14cbdd` ↔ `/us/usc/t16/s45f/c/5`.
- Title 16 @ 119-102not101 — **two counts, don't conflate them (ADR-0005):**
  - raw `<section>` elements: **5,393**; 523 repealed / 102 omitted / 19 transferred.
  - real code sections the parser emits: **5,095**; 522 repealed / 102 omitted / 19 transferred.
  - The 298-element gap is `<section>` inside `<quotedContent>` — statutory text quoted by amending
    acts, with no `@identifier` and no `@id`. One of them is marked repealed, hence 523 vs 522.
  - The file's **single `reserved` is on a `<subchapter>`** (`/us/usc/t16/ch1/schXCVII`), not a
    section. Section status counts total 643, never 644.
- **Never commit `data/`** — the RP zips (measured ~9 GB via `titlesAffected`; 40–80 GB only if
  every title were fetched at every RP) are gitignored; the corpus of record is the S3 mirror
  (ADR-0013).

## Commands

```
make dev        # the API alone: /api/v1, the citation redirector at /us/usc, /docs
make dev-web    # the reader alone on :4321 (Astro), against API_BASE_URL
make dev-all    # the whole site on :8000 — Caddy in front of both, as deployed
make dev-data   # seed release_points from the RP inventory, then load Title 16 at 119-99
                # (downloaded, ~5 MB) and 119-102not101 (from samples/) — what the API
                # integration tests need; they skip without it
make ci-data    # the same two release points with NO network: inventory from
                # tests/fixtures/releasepoints.json, 119-99 from a committed zip. What CI
                # uses — never fetch from uscode.house.gov on every push (ADR-0013).
                # Runs `make ci-classification-data` first, which copies the committed
                # classification slices to the filenames OLRC publishes them at and loads
                # them through `python -m ingest classification --from-file` (ADR-0067).
                # Runs `make ci-layers` as well.
make ci-layers  # sync the sets held in provenance/store into data/layers/live, the directory
                # LAYERS_DIR names in docker-compose.yml (ADR-0103). No network, no database.
make loadtest   # hey against the top routes → docs/verification/loadtest.json; needs
                # `make dev-all` running and `brew install hey`
make test       # uv run pytest (-m 'not slow') — the specification; nothing merges without it green
make test-web   # vitest: the USLM renderer + reading-text extraction, the reference rules,
                # the document redline, url/cache/preview helpers — and the guide ratchet
                # (ADR-0038), which fails when a route or an ADR is in no guide chapter
make test-a11y  # the accessibility scan alone (ADR-0039): axe-core over docs/a11y/routes.json at
                # three viewports, both themes, forced-colors and eighteen interactive states →
                # docs/verification/a11y.json. Fails on any violation not in
                # docs/a11y/known-violations.json. Needs `make dev-all` running.
make test-e2e   # playwright: what only a browser can answer — the theme toggle (light default,
                # persistence, no sticky-height cost), the hover preview's three WCAG
                # 1.4.13 clauses, sticky geometry, scroll-margin-top, the citation box end to
                # end — plus every scenario block in the user guide, run as a test
                # (ADR-0038). Needs `make dev-all` running.
make shots      # headless screenshots at 375, 1280, 320 and 1280-at-200%-zoom → docs/screenshots/
                # (68 PNGs). Fails if a page scrolls sideways at any of them — WCAG 1.4.10 and
                # 1.4.4 — with the same known-violations ratchet as make test-a11y (ADR-0039)
make demo-video # replay the guide's `demo: true` scenarios with their captions on screen
                # → docs/demo/uscode-demo.mp4 (gitignored) + .vtt/scenes.json (committed);
                # needs `make dev-all` running and `brew install ffmpeg` (ADR-0038)
make test-slow  # full-sample parser integration tests (~4 s): counts vs samples/, memory bound
make test-all   # both
make fixtures   # regenerate tests/fixtures/usc16_slice.xml from samples/uslm1/usc16.xml
                # and the golden source layer (scripts/layer_fixture.py, ADR-0101)
uv run python scripts/text_stream.py [--samples]
                # the text stream's length and digest for every section of the committed
                # fixtures → docs/verification/text-stream.json; with --samples, one digest
                # per file over the four whole samples → text-stream-samples.json
                # (ADR-0101). No database, no network. The reader's side of --samples:
                # cd frontend && TEXT_STREAM_SAMPLES=1 npx vitest run tests/textstream.test.ts
uv run --group layers python -m provenance collect|sizes|run [CITATION…] [--set pilot] [--offline]
                # the source-layer pipeline (ADR-0101): a section's packet; the size of
                # each request; attribute, check, review and a report of tokens and cost.
                # sizes and run read LAYERS_ANTHROPIC_API_KEY. Writes under data/layers/,
                # or the directory LAYERS_WORK_DIR names. run --wait SECONDS exits 75 with
                # its batch open, and the same command continues it (ADR-0105).
uv run python -m provenance run --set ID --session [--offline]
                # the same steps with each request written as files under
                # {LAYERS_WORK_DIR}/session/ID and the answers read from there; exits 75
                # while an answer is missing (ADR-0106). No key, no request sent.
uv run python -m provenance run --set ID --session --offline --carry-from LABEL
                # the same, reading the answer stored for a request at release point LABEL
                # where the store has none for it (ADR-0122).
uv run python -m provenance refresh [--title N]… [--write] [--summary PATH] [--body PATH]
                # the sections of the titles that have layers whose version on the site has
                # none in provenance/store, each carried from its earlier layer or listed
                # to be built (ADR-0141). Prints what it would write; --write writes the
                # set t{title}-r{release} under the store and the descriptors of the sets
                # to build. No model, no key.
uv run python -m provenance refresh --build [--limit N] [--session] [--wait SECONDS]
                # build the sets a refresh listed, with run's steps, and write what passes
                # under the store. Builds nothing where more than N sections wait (25;
                # 0 for no limit) or where no key is set and --session is not given.
uv run python scripts/layer_refresh_check.py [--offline]
                # replay Title 34's refresh from 119-121 to 119-154 against the site →
                # docs/verification/layer-refresh.json (ADR-0141). About 285 requests.
uv run python -m provenance run --set ID --session --at-once 4
                # the same, reading four sections at the same time (ADR-0135); collect and
                # sizes take --at-once too.
uv run python -m provenance check-answer CITATION FILE | check-answer --review REQUEST FILE
                # an answer file's form, and for an attribution the step-3 checks.
uv run python -m provenance collect|check-answer IDENTIFIER [FILE] --part N --words LIMIT
                # one part of a section asked in parts of at most LIMIT words of text
                # (ADR-0132): its packet, or the check of its answer, which also reports
                # an entry that rests on a note paragraph the part's request leaves out.
uv run python -m provenance publish --set ID [--layers DIR] [--to DIR] [--write]
                # the layers a run passed, as objects and a manifest under
                # data/layers/publish (ADR-0102); --write records the set in its descriptor.
uv run python -m provenance record --set ID [--site URL] [--report PATH] [--store DIR] [--write]
                # a set the site holds, live or staged, as its descriptor records it
                # (ADR-0105); --report writes the report of its build to a file, and
                # --store copies the set's files into a store such as provenance/store.
uv run python -m provenance names [--set ID] [--store DIR] [--offline] [--write]
                # how many layers of each set in provenance/store change when each law takes
                # the name the collector reads now (ADR-0117); --write writes those sets,
                # records their manifests and deletes the objects no manifest names.
uv run python scripts/layer_text.py SET… [--store DIR] [--offline] [--out FILE]
                # each layer of the sets with the XML the Code site serves for its section,
                # and the layer's content hash against the site's; exits 1 when one differs.
                # The reader's check of the text over that file:
                # cd frontend && LAYER_TEXT=FILE npx vitest run tests/layertext.test.ts
uv run python scripts/layer_audit.py SET… [--online] [--out DIR]
                # the Act text each packet of the sets holds for the section's own law, read
                # before a set is attributed: OK where a text is the section the law sets out
                # or a provision that prints the section's number, and otherwise NONE, PAGE,
                # PLAIN, CUT or OPEN. Reads the collector's cache under LAYERS_WORK_DIR;
                # exits 1 when a section is not OK. No model, no key.
LAYERS_API_TOKENS='{"statutes.linkedlegislation.org": {"token": "…", "delay": 0.1}}'
                # in the environment of a collector run: the token and the pause for a host
                # that knows the caller (ADR-0131).
uv run python scripts/layer_cost.py [--sizes SIZES.json …]
                # a section's bill fitted to the input tokens of its attribution request,
                # over the sets in provenance/store built through Message Batches →
                # docs/verification/layer-cost.json (ADR-0105's addendum); --sizes prints
                # what the fit gives for the output of `python -m provenance sizes`.
bash deploy/layers-build.sh SET | --resume | --status
                # on the box: build a set, copy it to S3 and stage it; continue the builds
                # that are waiting on a batch; list them (ADR-0105).
python3 deploy/layers_sync.py --root DIR --from s3://…|DIR [--stage ID]
                # the published sets into the directory LAYERS_DIR names, and live.json.
                # On the box: bash deploy/layers-sync.sh
uv run python scripts/amendment_counts.py [PATH…] [--csv OUT] [--json OUT] [--layers DIR] [--top N]
                # the Acts that have amended each section, counted from its source credit
                # (ADR-0125). With no path: the fixtures → docs/verification/
                # amendment-counts.json. A path is a title's XML file or a zip of them;
                # --csv writes a row per section, --layers adds the layer columns.
                # No database, no network, no model.
uv run python scripts/inline_elements.py
                # recount which USLM elements occur in running prose across the committed
                # samples → docs/verification/inline-elements.json, which tests/uslm.test.ts
                # reads element by element (ADR-0040). No database, no network.
uv run python scripts/ladder.py
                # how deep the (a)/(1)/(A)/(i) ladder goes and how wide its numbers get,
                # across the committed samples → docs/verification/ladder.json (ADR-0054).
                # frontend/tests/e2e/typography.spec.ts reads the depth it reports. No
                # database, no network.
uv run python scripts/contrast.py
                # compute every declared colour pair from site.scss's token block, both
                # themes → docs/verification/contrast.json (ADR-0042). Exits non-zero on a
                # failure, so it is a check as well as a generator.
uv run --with "fonttools[woff]" python scripts/fonts.py
                # rebuild the two self-hosted faces from pinned google/fonts commits →
                # frontend/public/fonts/ + docs/verification/fonts.json (ADR-0052). Byte
                # reproducible; fontTools is deliberately not a project dependency.
make diffcost   # what the API's redline costs with and without the @id guid churn, per
                # section -> docs/verification/diffcost.json (ADR-0066). Times the diff in
                # process, so the endpoint's own rate limiter is not in the way. Needs
                # `make dev-all` running.
make measure    # characters per rendered line of statutory text at 375/768/1280 in both
                # reading densities, and the scroll length of three sections in each
                # → docs/verification/measure.json (ADR-0052, ADR-0054). Exits non-zero
                # when a median leaves 62–70 — the same check `make test-e2e` now runs on
                # every push, over scripts/measure-lines.mjs; what only this target
                # produces is the scroll lengths, which gate nothing and so carry the
                # commit they were measured at. Needs `make dev-all` running.
uv run python scripts/search_eval.py score
                # score every scoring profile in storage/searchquery.py against
                # docs/verification/search-judgements.json → search-relevance.json
                # (ADR-0049). `pool` instead of `score` prints the candidates to grade,
                # from every profile, so no profile is judged against another's set.
                # Needs a cluster with the corpus indexed.
make verify     # (TBD — stub, exits 1) full-corpus counts vs source XML → docs/verification/, PLAN §11.5, Day 7
docker compose up --build   # full containerized stack (db + api) instead of `make dev`'s local API
```

The `python -m ingest …` CLI reference (inventory, fetch, backfill, mirror, load-all, load,
reindex_search, verify, verify-downloads, headings, nested-sections) and `scripts/vendor_apidocs.py` are in the **`ingest-cli`
skill** (`.claude/skills/ingest-cli/SKILL.md`) — loaded on demand rather than every session.

Stack: see `pyproject.toml`, `package.json` and `docker-compose.yml`. What they don't say: the `api`
service builds from `Dockerfile` with UV_PROJECT_ENVIRONMENT=/opt/venv so the dev bind mount doesn't
shadow the container venv; `db/config.py` reads `DATABASE_URL` (see `.env.example`) and Alembic's
`env.py` pulls the same setting and `target_metadata` from `db.models.Base`, so there is no separate URL
to keep in sync. Node 20+ is required — the Astro frontend (ADR-0011) landed in Session 7 and
`make test-web` runs under it.

## Documentation duties (PLAN §11) — non-negotiable, this project is built in the open

1. **Every session ends by updating `BUILDLOG.md`** — one entry per session, in the format at the top
   of that file: date, tool/model, what was asked, what was decided (link ADRs), commits produced,
   what was verified and how to re-check it. Write it while context is hot, before the session ends.
2. **`docs/adr/`** — one short ADR per consequential decision. Skeptics audit reasoning, not results.
3. **Commit discipline** — small commits, imperative messages, preserve `Co-Authored-By` trailers.
   The git history is the walkthrough.
4. **Provenance manifests** — every ingest writes `data/manifests/{release}.json`: source URL,
   download timestamp, zip sha256, per-title section/element counts. Anyone can re-download and
   confirm.
5. **Verification artifacts committed** to `docs/verification/`, regenerated by `make verify` —
   reliability claims must be reproducible commands, not assertions.
6. **A user-visible change updates the user guide in the same session** (ADR-0038). The chapters are
   `frontend/src/pages/guide/*.md`; a behavioural claim carries a ` ```scenario ` block, which is
   simultaneously the Playwright test (`tests/e2e/guide.spec.ts`) and a scene of `make demo-video`.
   This is not on trust: `frontend/tests/guide.test.ts` fails when a reader route is in no chapter's
   `covers.routes`, or an ADR is in neither a chapter's `covers.adrs` nor its infrastructure
   exemption list — so a new page or a new decision turns `make test-web` red until the guide
   accounts for it. Scenarios must be answerable from the CI fixture corpus (Title 16 at `119-99`
   and `119-102not101`) unless marked `data: corpus`, which skips in CI.
7. **Guide prose describes behaviour, not rationale.** The chapters say what a feature is and what
   it does; *why it was built that way* goes in the ADR. Concretely, and each of these was edited
   out of the guide once already: no justifying clause after a factual statement; no aphoristic
   closing line; no "not X — it is Y" as a default sentence shape; no teaser or rhetorical-question
   headings (name the content — "Limitations", "Rate limits", not "What this does not promise"); no
   announcing a count before a list; no presuming the reader's knowledge or that something "will
   catch you out"; no incident narratives as evidence (the crawler traffic, the stale search-syntax
   page — those are ADR-0037 and ADR-0038's business); no moralising or absolutes. Full rules in
   `~/.claude/CLAUDE.md`. The same applies to `docs/demo/scenes.json` captions, which are the
   guide's own sentences.

## Model assignment

The per-workstream agent/model table is **PLAN §7** — read it there. Rhythm per module: plan (Opus) →
approve → implement in a worktree → tests pass → fresh-context reviewer reads the diff → merge. Merge
order: schema → ingest → API → web → auth.

## External source etiquette

uscode.house.gov needs no credentials, but be polite: sequential downloads, ~1 req/sec, cache
everything, descriptive User-Agent. Reuse [dreamproit/loadusc-xcitedb](https://github.com/dreamproit/loadusc-xcitedb)
for the RP inventory/downloader and [dreamproit/versions](https://github.com/dreamproit/versions)
for the temporal diff approach — don't rediscover solved problems.
