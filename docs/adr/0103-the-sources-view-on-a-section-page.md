# ADR-0103 — The Sources view: a layer marked over a section's text when the reader asks

**Status:** accepted (2026-12-06)

**Related:** ADR-0101 (the layer file and the method), ADR-0102 (the store, the sync and the
routes), ADR-0024 and ADR-0041 (the hover preview), ADR-0033 (the copy column), ADR-0034 (a feature
switched off in the reader), ADR-0042 and ADR-0052 (the tokens and their contrast), ADR-0046 (the
script budget), ADR-0053 (the design page), ADR-0055 (the keyboard map), ADR-0056 (a disclosure in
the chrome), ADR-0060 (the notes' disclosures).

## Context

ADR-0101 defines a sources layer: the spans of a section's text, each with the Act or the editors
it comes from. ADR-0102 publishes layers in sets and serves them at `/api/v1/layers`. This decides
how a section page shows one.

A page load fetches no layer and none of the view's code. The text on the page is the same with
the view open or closed. Each source is told from the others by a line as well as a colour. The
view can be switched off or removed without a change to the rest of the reader, and a second kind
of layer uses the same parts.

## Decision

### 1. Where a control is offered

`layerOffers` (`frontend/src/lib/layers.ts`) decides, from the section answer and three facts of
the page. A control is offered when

1. the page shows the newest release point its title has,
2. the section answer's `layers` lists the layer (ADR-0102), and
3. the layer's entry in `READER_LAYERS` is enabled. For `sources` that is `SOURCES_ENABLED` in
   `lib/features.ts`, now `true`.

The control's address is the `href` the answer gives, which carries `?v=`. A page that is cached
without limit (a pinned release point that holds the section) asks the hash form without `?v=`,
and so receives the layer current for that text.

`?set={id}` on a page's address offers the layer of that set by the hash form with `?set=`,
whether or not the answer lists it. That is how a staged set is read in the reader.

### 2. Loading when the control is opened

`LayerControl.astro` is a `<details class="lyrctl">` after `CompareWith` on the section header. Its
inline script is the only code a page load runs. It keeps the control's state in `data-state`
(`loading`, `ready`, `failed`), writes what is happening to a `role="status"` line, sets
`aria-busy` while loading, and offers **Try again** after a failure. A `429` is said by name.

The view's code is `frontend/src/layers/`, bundled by Astro from the one processed `<script>` in
`LayerCode.astro`. `LayerCodeHeld.astro` renders that component to a string and writes it inside
`<template data-layer-code>`, so the page holds the bundle's address in a tag the browser does not
run. Opening the control fetches the layer file and, by copying that tag into `<head>`, the code,
at once. The code registers `window.uscLayers` and the script starts the view by the layer's name.

`?view={name}` opens the control on arrival. Opening or closing it sets or removes that parameter
with `history.replaceState`.

The key `o` is in `lib/shortcuts.ts` when `SOURCES_ENABLED`. `KeyboardNav` dispatches a cancelable
`usc:layer` event with the layer's name; the control toggles and cancels it. On a page with no
control the event is not cancelled and the key is left to the browser.

### 3. The engine

`layers/engine.ts` has no knowledge of what a layer means.

- `pageText(article)` reads the article's text nodes in document order, outside the source credit
  and the notes (`uslm-details`) and outside any element the overlay added (`data-layer-ui`). That
  is ADR-0101's text stream, read from the rendered page.
- `matches(page, layer)` is true when the page's text has the layer's `text_length`, its SHA-256 is
  the layer's `text_sha256`, and the layer's spans, end to end, are that text. A view marks nothing
  over a page that does not match, and says "Sources are not available for this version of the
  text."
- `applyMarks(page, ranges)` wraps each range in `<mark>` elements. A text node a range covers in
  part is replaced by pieces. White space at either end of a covered piece stays outside the mark.
  The original text nodes are kept, and `remove()` puts each back, so the article's markup after
  the view is closed is the markup the server sent.

A mark adds no character. A key printed beside a passage is generated content
(`mark.lyr[data-key]::before`).

### 4. The sources model

`layers/sources.ts` turns a layer into what the view draws.

| Role | Sources | Key | Mark |
|---|---|---|---|
| base | the Act with the most `enacted` characters, or with the most characters when no span is `enacted` | `’68` | `lyr--base`, not marked until the reader asks |
| amending | each other Act with words in the text, by date | `’78`, and `’76a`, `’76b` for two Acts of one year | `lyr--t1` to `lyr--t6`, repeating after six |
| editors | the Code's editors | `Ed.` | `lyr--ed` |
| open | words with no source | `?` | `lyr--open` |
| unused | an Act the layer lists with no words in the text | its year | listed last, with the note that names it |

A **passage** is a maximal run of spans of one source; a span of another source ends it. A source's
share is its characters over the section's, white space left out. A span of kind
`editorial-under-law` has its Act's slot and `lyr--under`. A span with `sic` has `lyr--sic` beside
its source's class.

### 5. The marks and their tokens

| Class | Fill | Line |
|---|---|---|
| `lyr--t1` | `--mark-1` | `--mark-1-line`, solid |
| `lyr--t2` | `--mark-2` | `--mark-2-line`, double |
| `lyr--t3` | `--mark-3` | `--mark-3-line`, dashed |
| `lyr--t4` | `--mark-4` | `--mark-4-line`, solid, 0.18em |
| `lyr--t5` | `--mark-5` | `--mark-5-line`, dashed, 0.16em |
| `lyr--t6` | `--mark-6` | `--mark-6-line`, double, 0.12em |
| `lyr--under` | its Act's | its Act's, dotted |
| `lyr--ed` | `--mark-ed` | `--muted`, dotted |
| `lyr--base` | none | `--edge`, solid |
| `lyr--open` | none | a dashed outline in `--edge` |
| `lyr--sic` | its source's | `--danger`, wavy |
| `lyr--at` | its source's | `--target-edge`, solid, 0.22em: the passage whose card is open |

The thirteen tokens are in `:root` and in `:root[data-theme="dark"]`. `color-pairs.json` gains 34
pairs: on each fill, `--ink` and `--link` at 4.5:1 and the line and `--danger` at 3:1; each line on
`--page` at 4.5:1, since the legend prints a key in it; on the editors' fill `--ink`, `--link`,
`--muted` and `--danger`. `contrast.json` is 55 pairs, 110 checks, 0 failures.

In a forced-colours mode a mark is `Canvas` and `CanvasText` with its line kept. On paper the marks
print with their fills (`print-color-adjust: exact`), the legend prints when the view is open, and
the controls do not.

### 6. The card

`div.lyrcard[role="dialog"]`, one for the page, appended to `<body>` and placed at document
coordinates beside the passage. Below 40em it is a sheet fixed to the foot of the window.

- Resting the pointer on a mark opens it after 250 ms. It closes 300 ms after the pointer leaves
  both the mark and the card.
- A click or a tap on a mark pins it. A click on the same mark, on the card's **Close**, or outside
  the card, the marks and the panel closes it.
- `Esc` closes it and returns focus to the control it was opened from. A card dismissed with `Esc`
  stays closed while the pointer rests on the same mark (ADR-0041's latch).
- A link inside a marked passage keeps ADR-0024's preview, and a click on it follows the link.
- A selection made in the text does not open the card.

It gives the source's key and name; an Act's title, date and Statutes at Large citation; a sentence
for the span's kind; `orig` as "In place of …"; the paragraph of the notes named by `ref`, quoted,
under its note's heading, which links to `#section-notes`; the footnote or note named by `sic`; a
link to the Act on the statutes site; and the passage's place among its source's passages, with
**Previous** and **Next**.

### 7. The legend and the table

The panel under the control lists the sources in the model's order. A row has the source's sample
mark and key, its name as a button, its Act's title, date, citation and share, a link to the Act,
and two buttons that step through its passages. A step scrolls to the passage, opens its card
pinned under the sticky stack and moves focus into it.

Pressing a source's name marks that source alone (`aria-pressed`), and pressing it again marks
every source. The options are **Mark the words of** the base Act (off), **Mark the editors' words**
(on) and **Print each source's key in the text** (off, kept in `localStorage["usc-layer-keys"]`).
**About these marks** states the method in two paragraphs and links to guide chapter 11.

**Sources by provision** opens `details#sources-by-provision`, written into
`div[data-layer-table]` after the article: one row for each block of the layer that holds words,
with the sources of those words, their kinds and the notes they rest on.

### 8. A set held in the repository, and a sync with more than one source

`provenance/store/` holds one set in ADR-0102's layout: `demo-hand`, the hand-attributed layers of
16 U.S.C. 1241 and 20 U.S.C. 1681, which are also the golden fixtures
(`tests/fixtures/layers/`). `scripts/layer_fixture.py` writes the fixtures, the store and the
descriptor `provenance/sets/demo-hand.json`, and rewrites the store only when a layer's content
changes.

`deploy/layers_sync.py` takes `--from` more than once and takes each file from the first source
that has the file its digest names. `deploy/layers-sync.sh` passes `provenance/store` and then the
S3 prefix. A deploy of this change makes the two sections live with no read from S3. This amends
ADR-0102's section 3, which had one source, and its section 7, which had the view switched off.

`make ci-layers` runs the sync from `provenance/store` into `data/layers/live`; `make ci-data` and
`make dev-data` include it, and the compose file's `api` service reads that directory. The fixture
corpus holds 16 U.S.C. 1241, so the browser suite, the accessibility matrix and the guide's
scenarios run the view in CI.

### 9. A second kind of layer

`READER_LAYERS` gains an entry (its name, label, messages, guide chapter and switch) and `VIEWS` in
`layers/index.ts` gains a function from a mount and a layer file to `{show(), hide()}`. The control,
the loading, the engine, `usc:layer` and the offer rule are shared.

### 10. Removal

Setting `SOURCES_ENABLED` to `false` removes the control and its held script tag from section
pages and the key from the keyboard map. The feature in the reader is `frontend/src/layers/`, `lib/layers.ts`,
`LayerControl.astro`, `LayerCode.astro`, `LayerCodeHeld.astro`, the control's two lines and the
table's `div` in `us/usc/[...identifier].astro`, the `sources` entry in `lib/shortcuts.ts` and its
case in `KeyboardNav.astro`, the block "layers over the text" and the `--mark-*` tokens in
`site.scss`, the specimens on `/app/design`, and guide chapter 11.

## Consequences

- A section page's inline script is 48,239 → 51,711 bytes (budget 48,500 → 52,000), and every
  other route with `KeyboardNav` pays 134 bytes for the key's case. The code fetched when a control
  is opened is 22,751 bytes minified before compression, under a ceiling of its own
  (`on_demand.layers`, 23,000) in `docs/js-budgets.json`.
- The view shows the layer of the newest release point alone. A page at an earlier release point
  has no control, including one whose text is the same.
- A page cached without limit holds no layer version, so its layer is fetched with
  `max-age=300` and not `immutable`.
- `/app/design` shows the marks as specimens. The control, the legend and the card need a layer
  and are not on that page; the accessibility matrix scans them on 16 U.S.C. 1241.
- A key printed before a passage can end a line apart from the passage's first word.
- A card opened by hover is not reachable by keyboard from the text. The keyboard route to a
  passage's card is the legend's step buttons.
- Printing from the dark theme prints the dark tokens, for the marks as for the rest of the page:
  the print block's `:root` tokens lose to `:root[data-theme="dark"]`. Not changed here.
- The repository holds layer files for one set, 5,976 bytes. Every other set is in S3.

## Verification

`frontend/tests/layers.test.ts`: over the server's HTML for both fixture sections, the page's text
is the layer's, marking adds and removes no character, removing the marks restores the markup, and
a layer for another text or with other spans is refused; the model's roles, keys, slots, passages
and shares; the card's and the table's facts; every mark class has a rule, and no rule names an
element of the Code's markup. `frontend/tests/readerlayers.test.ts`: the offer rule.
`frontend/tests/jsbudget.test.ts`: the page's bytes and the on-demand ceiling.
`tests/test_layers.py`: the sync over two sources and the store against the fixtures.
`frontend/tests/e2e/sources.spec.ts`: a page load requests neither the layer nor the code; opening
marks the text and closing restores the article's `innerHTML`; the loading, failure, `429` and
mismatch messages; `?view=`, the key, the legend, the keys, the steps, the table, the card by
pointer, click and `Esc`, and the sheet at 390px. The accessibility matrix gains the route
`section-sources` and the states `sources-card` and `sources-keys`.

```
make ci-layers
cd frontend && npx vitest run tests/layers.test.ts tests/readerlayers.test.ts tests/jsbudget.test.ts
cd frontend && npx playwright test tests/e2e/sources.spec.ts --trace off
uv run python scripts/contrast.py
```
