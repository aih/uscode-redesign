# ADR-0113 — A footnote is a raised marker, a note the marker opens, and a list after the text

**Status:** accepted (2026-12-06).

**Related:** ADR-0040 (inline and block elements), ADR-0054 (the kinds of text in the column),
ADR-0055 (In this section, `RenderOptions.anchors`), ADR-0060 (the Source and Notes disclosures),
ADR-0101 (the text stream), ADR-0103 (the Sources view), ADR-0033 (the copy control), ADR-0046
(the script budgets), ADR-0024 and ADR-0041 (the hover preview), ADR-0007 (a section version is
stored once), ADR-0028 (the search index).

## Context

On 2026-12-06 Ari sent a screenshot of 27 U.S.C. 122b(b)(1) with the Sources view on: after
"section 230(f) of title 47" the page printed the marker `1`, a bold `1` and the sentence "So in
original. Probably should be followed by a closing parenthesis." inside the sentence of the
statute, and asked for footnotes that are accessible and unobtrusive on a laptop and on a phone.

The source writes a footnote where its first marker is:

- USLM 1.x: `<ref class="footnoteRef" idref="fn002001">1</ref><note type="footnote"
  id="fn002001"><num>1</num> So in original. …</note>`
- USLM 2.x: `<ref class="footnoteRef" idref="…">1</ref><footnote id="…"><num><sup>1</sup></num>
  …</footnote>`

A later marker of the same note stands alone. `uslm.ts` rendered the marker as a reference and the
note as an inline `note` (ADR-0040), so the whole note read as part of the sentence.

Counted over the committed samples:

| Sample | Notes | Markers | Sections with a footnote | Most notes in a section | Most markers of one note |
| --- | --- | --- | --- | --- | --- |
| `uslm1/usc16.xml` | 885 | 962 | 719 of 5,095 | 16 | 4 |
| `uslm2/usc16.xml` | 854 | 1,077 | 695 | 16 | 12 |
| `uslm2/usc49.xml` | 191 | 237 | 125 | 3 | 4 |
| `uslm2/usc01.xml` | 6 | 7 | 2 | 1 | 2 |

Every note follows its first marker directly. None is inside `<notes>` or `<sourceCredit>`. 39 of
the USLM 2.x notes are inside a provision's `<num>`, and 4 sections of `uslm1/usc16.xml` carry a
footnote on the section's own heading.

Two things bound the design. The text stream (ADR-0101) is the article's text nodes in document
order outside the source credit and the notes, and a Sources layer's spans are offsets into it; the
reader's engine refuses a layer whose length or digest is not the page's text (ADR-0103). The note's
text is in that stream. And the section route's inline script was 51,823 bytes against a ceiling
of 52,000 (`docs/js-budgets.json`).

The first form of this decision gave hover the marker's `title`, the browser's tooltip, and left
the API's `heading` as the parsers wrote it: the heading element's whole text, so a footnote on a
heading was run in with its words ("Establishment of Jimmy Carter National Historic Site 11 So in
original. Probably should be “Historical Park”. See Codification note below."). The same day Ari
asked for both to be fixed: a styled card on hover, and footnote text out of the headings in the
tables of contents and the search results. Decisions 5, 8 and 11 are in their second form.

## Decision

1. **The marker is a raised figure that is a button.** `<sup class="fnref"><button type="button"
   popovertarget="footnote-1-text" aria-label="Footnote 1" aria-describedby="footnote-1-text"
   title="{the note's text}">1</button></sup>`. It is set in the interface face at 0.72em, in the
   link colour, raised by position so the line it is on keeps its height. Its pointer and touch
   area extends 0.75em above and below the figure. A screen reader reads the note as the button's
   description.
2. **The note stays where the source has it, hidden, and is a popover.** `<span class="fn"
   id="footnote-1-text" popover role="note">`, with no `aria-label`: Chromium computes the
   description of a marker from the label of the element it names, where there is one, in place of
   the element's words. The text stream is unchanged:
   `textStream()` and the layer engine's `pageText` read the same text in the same order as before,
   on all 11,512 sections of the four samples (`tests/textstream.test.ts` with
   `TEXT_STREAM_SAMPLES=1`), and a layer built before this change still applies.
3. **The browser opens and closes it.** The HTML `popover` attribute and `popovertarget`: a click,
   a tap, <kbd>Enter</kbd> or <kbd>Space</kbd> on the marker toggles the note, <kbd>Esc</kbd> or a
   click elsewhere closes it, the marker keeps the focus, and one note is open at a time. None
   of that is script.
4. **From 40em the open note is a card at its marker; below 40em it is a sheet along the bottom of
   the window.** The card uses CSS anchor positioning with the marker as the popover's implicit
   anchor (`position-area: block-end span-inline-end`, `position-try-fallbacks` to above and to the
   other side), is `position: fixed`, at most 24rem wide and 20rem tall. A browser with `popover`
   and without anchor positioning shows the sheet at every width. A browser without `popover` keeps
   the note `display: none`.
5. **A mouse resting on a marker opens the same card.** `FootnoteHover.astro` is one inline
   script, 1,615 bytes, on the section page and on `/app/design`. 300 ms on a marker calls
   `showPopover({ source: marker })` on its note, which makes the marker the note's invoker and so
   the card's anchor. 250 ms after the pointer has left both the marker and the card it calls
   `hidePopover()`; the pointer reaching the card cancels that. The delays are the hover
   preview's (ADR-0024). <kbd>Esc</kbd> closes the card with the pointer where it is, since the
   note is `popover="auto"`, and it opens again only after the pointer has left the marker and
   come back. A click on the marker keeps a card the pointer opened: the script cancels the
   click's own toggle and stops closing that note, which then stays until <kbd>Esc</kbd>, a click
   elsewhere or a second click on the marker. The script runs behind `(hover: hover) and
   (pointer: fine)` and takes the `title` off a marker the pointer reaches, so the browser's
   tooltip is not drawn over the card. Where the script does not run, the `title` is the note for
   a pointer. Nothing takes the focus. The marker of an open note is drawn as under the pointer
   (`.fnref:has(+ .fn:popover-open)`).
6. **A section's footnotes are listed after its text**, in a third disclosure,
   `<details class="uslm-details uslm-footnotes" id="section-footnotes">` with the summary
   **Footnotes**, before the source credit. It opens and closes as Source and Notes do (ADR-0060).
   Each row has the note's number and text and a link back to its marker (`↩`, "Back to footnote 1
   in the text"); a note with several markers has one link for each, lettered. A footnote inside
   the source credit or the notes is listed at the end of that block under a **Footnotes** label.
   **In this section** has a **Footnotes** row when the text has one.
7. **Ids are by position and written once per document.** `footnote-N` (the row), `footnote-N-text`
   (the popover), `footnote-N-ref` and `footnote-N-ref-K` (the markers), where N is the note's
   position in the section. The source's own ids repeat across sections. They are written under
   `RenderOptions.anchors` (ADR-0055). A render without it, which is the hover card and a further
   occurrence under one identifier (ADR-0021), writes the marker as a plain `<sup class="fnref">`,
   the note with `hidden`, and the list without links back.
8. **A footnote on a section's heading is a marker on the page's `<h1>`.** `sectionHeading()` in
   `uslm.ts` returns the heading's words without the marker and the note, and markup for the
   `<h1>` in which the footnote is written as in the text: the button, and the popover beside it.
   The `<h1>` is outside the article, so the text stream does not hold it. The copy of the heading
   inside the article is hidden on a section page and keeps a plain marker and a `hidden` note, so
   the ids are the `<h1>`'s, and a later marker of the same note in the text opens the note on the
   heading. The section page uses the words for the document title, the breadcrumb, the section
   bar and its own row in the chapter rail; the hover preview uses the words. The note's own number is set bold by `.fn .uslm-num`,
   since `.section-body`'s rule does not reach the `<h1>`.
9. **The copy control leaves out the marker, the note and the list** (`NOT_TEXT` in
   `CopyColumn.astro`), as it leaves out the notes and the source credit.
10. **On paper** the marker prints as its figure and the list prints as the notes do, without the
    links back.

11. **A stored designator and heading leave out the footnotes set in them.** `_label` in
    `ingest/base.py` reads the text of a `<num>` or a `<heading>` without a footnote's reference
    mark and without its body, for both generations, and `SectionRecord.num`, `.heading` and the
    structure pass's records use it: `Small Unmanned aircraft safety standards`, where the
    element's whole text is `Small Unmanned 11 So in original. Probably should not be capitalized.
    aircraft safety standards`. The note is in the section's XML, where the reader shows it.
    `outline()` in `uslm.ts` reads a provision's number and heading the same way for **In this
    section**.

    A section version's `num` and `heading` are written when its text first arrives (ADR-0007),
    so the rows already stored are read again by `python -m ingest headings` (`ingest/headings.py`):

    - **Sections**, from the stored XML. A footnote is inside a section's designator or heading
      only when the word `footnote` (in `class="footnoteRef"`, `type="footnote"` or `<footnote`)
      comes before the first `/heading>` of its fragment. That is asked of the first 2,000
      characters of each row in SQL, `left(xml, 2000)`, a window of 20,000 version ids at a time,
      and a row whose prefix holds no `/heading>` is parsed too. The versions that pass are
      parsed, `labels()` is compared with the stored pair, and a row that differs is written.
    - **The levels above a section**, from each title's newest loaded file under `data/releases`,
      since `structure_nodes` holds no XML. Only a node whose `last_release_id` is that release
      point is compared. A title with no file on disk is reported and left.
    - The search documents of the changed rows get the new `num` and `heading` as partial
      updates (`update_section_labels`, `update_structure_labels` in `search_sync.py`), and the
      changed sections' version-change rows are computed again, since `heading_changed` compares
      the stored headings (ADR-0074).

    A second run writes nothing. `--dry-run` lists each change and writes nothing.
    `deploy/deploy-on-box.sh` runs it once after the search index step, under `timeout 900` and
    never fatal, and writes `$DATA_ROOT/headings-footnotes.done` when it has finished.

`/app/design` carries a footnote in its specimen provision, the axe matrix has the state
`footnote-open`, and `tests/e2e/footnotes.spec.ts` holds the behaviour in a browser, hover's
three clauses of WCAG 1.4.13 among it. `tests/test_headings.py` holds the parser, the command and
the API's answer.

## Alternatives declined

- **Moving the note out of the text into the list.** It changes the text stream, and every
  published layer of a section with a footnote would stop applying.
- **The marker's `title` as the whole of hover**, the first form of decision 5. It cost no script:
  the route had 289 bytes of inline script left under its ceiling. The tooltip is the browser's,
  in its own style and after its own delay.
- **A card shown by CSS alone**, `.fnref:hover + .fn`. <kbd>Esc</kbd> cannot close it, which WCAG
  1.4.13 asks of content that appears on hover.
- **`interestfor`**, the declarative hover and focus trigger. On 2026-12-06 it is in Chrome and
  Edge 142 and later and in no other engine.
- **Opening the note on hover with `marker.click()`.** It needs no `source` option, and it sends
  a click through every listener on the page.
- **Cleaning the stored string.** `… Historic Site 11 So in original. …` does not say where the
  note ends: the words after a note set inside a heading are the heading's (`Small Unmanned 11 So
  in original. Probably should not be capitalized. aircraft safety standards`).
- **Cleaning the heading in the API or the reader as it is served.** A table of contents row and
  a search result have the stored string and not the XML.
- **An Alembic data migration.** The existing ones are SQL statements. This one parses XML with
  the application's parsers, reads every title's file, and a failure in it would fail the deploy
  before the new images serve.

## Consequences

- A sentence with a footnote reads as the source's sentence with one raised figure in it.
- The section route's inline script is 53,484 bytes, 1,661 more: the hover script's 1,615 and the
  three class names added to the copy control's list. Its ceiling in `docs/js-budgets.json` goes
  from 52,000 to 54,000 and `/app/design`'s from 44,500 to 46,500 (45,827 bytes), each the
  measured size plus 200 rounded up to the next 500.
- A touch screen and a keyboard have no hover; they open the note with a tap or
  <kbd>Enter</kbd>.
- Anchor positioning is in Chrome 125, Safari 26 and Firefox 147 and later, and the marker as the
  implicit anchor of its popover in Chrome 133, Safari 26 and Firefox 147 and later. An earlier
  browser with `popover` shows the sheet on a wide window. `showPopover({ source })` is in Chrome
  137, Firefox 144 and Safari 26 and later; in Chrome 125 to 136 a card the pointer opens has no
  anchor.
- The API's `heading` and `num` are the element's words without its footnotes, for a section and
  for a level above it. A table of contents, the chapter rail, the previous and next links, a
  hover preview, a search result and `/api/v1/labels` print that. A caller that read the note out
  of `heading` reads it in the section's XML.
- On the local corpus (Titles 16 and 27, 5,142 versions) the command parsed 4 versions and
  changed 4: 16 U.S.C. 410hhhh, 410hhhh–2, 410kkkk and 566b. Across the four committed samples
  7 section headings and no structure heading hold a footnote. The deployed box holds 489,738
  versions; the pass has not been run there, and how long it takes there is not measured.
- A structure node last seen at an older release point than its title's newest keeps the heading
  that load wrote. A node of a title whose file is not on disk keeps its heading until the title
  is next loaded.
- A page of the reader that a browser or the proxy has cached keeps the old heading for as long
  as its cache policy lets it (ADR-0018). The rewrite moves the corpus generation, so the API's
  own cache is passed over at once (ADR-0078).
- With the Sources view on, a layer's marks reach inside the marker and the note, since both are in
  the text stream; in the 27 published layers that hold a footnote, the marker and the note are one
  span of the editors' words. Those marks are drawn as plain text, take no pointer and carry no
  key, so a marker looks and works the same with the view on, and a click on it opens the note and
  not the Sources card. A step from the legend or the card to the passage the marker is in
  underlines the marker with the rest of that passage. No section of the CI corpus has both a
  layer and a footnote; the check in a browser was 27 U.S.C. 122b on a local corpus, and
  `tests/layers.test.ts` holds the engine's side.
- The redline on `/app/diff` and `/app/versions` compares reading text (ADR-0026), in which a
  marker and its note are still part of their sentence.
