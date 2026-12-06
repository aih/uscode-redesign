# ADR-0111 — A footnote is a raised marker, a note the marker opens, and a list after the text

**Status:** accepted (2026-12-06).

**Related:** ADR-0040 (inline and block elements), ADR-0054 (the kinds of text in the column),
ADR-0055 (In this section, `RenderOptions.anchors`), ADR-0060 (the Source and Notes disclosures),
ADR-0101 (the text stream), ADR-0103 (the Sources view), ADR-0033 (the copy control), ADR-0046
(the script budgets).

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
text is in that stream. And the section route's inline script was 51,711 bytes against a ceiling
of 52,000 (`docs/js-budgets.json`).

## Decision

1. **The marker is a raised figure that is a button.** `<sup class="fnref"><button type="button"
   popovertarget="footnote-1-text" aria-label="Footnote 1" title="{the note's text}">1</button></sup>`.
   It is set in the interface face at 0.72em, in the link colour, raised by position so the line it
   is on keeps its height. Its pointer and touch area extends 0.75em above and below the figure.
2. **The note stays where the source has it, hidden, and is a popover.** `<span class="fn"
   id="footnote-1-text" popover role="note" aria-label="Footnote 1">`. The text stream is unchanged:
   `textStream()` and the layer engine's `pageText` read the same text in the same order as before,
   on all 11,512 sections of the four samples (`tests/textstream.test.ts` with
   `TEXT_STREAM_SAMPLES=1`), and a layer built before this change still applies.
3. **The browser opens and closes it.** The HTML `popover` attribute and `popovertarget`: a click,
   a tap, <kbd>Enter</kbd> or <kbd>Space</kbd> on the marker toggles the note, <kbd>Esc</kbd> or a
   click elsewhere closes it, the marker keeps the focus, and one note is open at a time. The
   page carries no script for it.
4. **From 40em the open note is a card at its marker; below 40em it is a sheet along the bottom of
   the window.** The card uses CSS anchor positioning with the marker as the popover's implicit
   anchor (`position-area: block-end span-inline-end`, `position-try-fallbacks` to above and to the
   other side), is `position: fixed`, at most 24rem wide and 20rem tall. A browser with `popover`
   and without anchor positioning shows the sheet at every width. A browser without `popover` keeps
   the note `display: none`.
5. **Hover is the marker's `title`.** The note's text is the button's `title`, which a pointer
   sees as the browser's tooltip and a screen reader reads as the button's description.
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
8. **A footnote on a section's heading leaves the heading's text.** `sectionHeading()` in `uslm.ts`
   returns the heading without the marker and the note, and markup in which the marker is a link to
   `#section-footnotes`. The section page uses the text for the document title, the breadcrumb, the
   section bar and the section's own row in the chapter rail, and the markup for the `<h1>`; the
   hover card uses the text.
9. **The copy control leaves out the marker, the note and the list** (`NOT_TEXT` in
   `CopyColumn.astro`), as it leaves out the notes and the source credit.
10. **On paper** the marker prints as its figure and the list prints as the notes do, without the
    links back.

`/app/design` carries a footnote in its specimen provision, the axe matrix has the state
`footnote-open`, and `tests/e2e/footnotes.spec.ts` holds the behaviour in a browser.

## Alternatives declined

- **Moving the note out of the text into the list.** It changes the text stream, and every
  published layer of a section with a footnote would stop applying.
- **A hover card drawn by a script**, on the terms of the citation preview (ADR-0024, ADR-0041).
  The route had 289 bytes of inline script left under its ceiling.
- **`interestfor`**, the declarative hover and focus trigger. On 2026-12-06 it is in Chrome and
  Edge 142 and later and in no other engine.

## Consequences

- A sentence with a footnote reads as the source's sentence with one raised figure in it.
- The section route's inline script is 51,757 bytes: 46 more, the three class names added to the
  copy control's list.
- A pointer that rests on a marker gets the browser's tooltip, in the browser's own style and
  after its own delay. A touch screen and a keyboard have no hover; they open the note.
- Anchor positioning is in Chrome 125, Safari 26 and Firefox 147 and later, and the marker as the
  implicit anchor of its popover in Chrome 133, Safari 26 and Firefox 147 and later. An earlier
  browser with `popover` shows the sheet on a wide window.
- The API's `heading` for a section with a footnote on its heading still holds the marker and the
  note run in ("Establishment of Jimmy Carter National Historic Site 11 So in original. …"). The
  chapter rail's other rows, a table of contents, the previous and next cards and a search result
  print that string. The parsers' `heading` is where that is decided, and a change there changes a
  stored field for every release point.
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
