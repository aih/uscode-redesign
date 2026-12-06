# ADR-0112 — Words the page does not display are in no passage of the Sources view

**Status:** accepted (2026-12-06). Amends ADR-0103.

**Related:** ADR-0101 (the text stream), ADR-0103 (the Sources view), ADR-0107 (the card).

## Context

A section's text stream begins with the section's number and heading (ADR-0101), and a layer has
spans for both. `render()` writes both into the article, and the stylesheet sets them
`display: none` there (`.section-body > .uslm-section > .uslm-num` and `.uslm-heading`), since the
page's `<h1>` prints them. ADR-0103's view marked those spans like any other. The marks had no box.

On 2026-12-06 the thread working on footnotes reported, from 27 U.S.C. 122b, that stepping to the
editors' first passage opened the card at the top-left corner of the page. The first editorial
span of a section is its number, and the card was placed from the rectangle of a mark that had
none.

In 277 of the 517 layers in `provenance/store`, the section's heading has the source and kind of
the words after it, and the two were one passage: 52 U.S.C. 30142's heading and its text are both
Pub. L. 92–225's. A step to that passage opened the card at the same corner, and the passage's key
was on the heading's mark, where it was not printed.

## Decision

1. **A span whose words the page does not display is in no passage.** `start()` reads the
   article's text nodes once, and a span is undisplayed when every text node it has words in sits
   in an element that is not displayed (`Element.checkVisibility()`, or an empty
   `getClientRects()` where a browser has no such method). `model(layer, displayed)` takes that as
   a predicate. An undisplayed span has `runOf` -1: it gets no mark and no card, it is not counted
   in a source's passages or in a card's "1 of 5", and it does not end a passage on either side of
   it.
2. **Its words still count toward its source.** The source is in the legend, and **Sources by
   provision** lists it in the row of the provision that holds the words. A source whose every
   word is undisplayed is listed with no count and no steps.
3. **The card and the key go on a mark the page displays.** A step opens the card at the first
   displayed mark of the passage, and `mark()` puts a passage's key on its first displayed mark.
   This covers a span that is displayed in part.
4. **`model(layer)` with no predicate is unchanged**, and so is every test that reads a layer
   without a page.

The `<h1>` is not marked. Its words are the section's number and heading as the page's own
template prints them, outside the article the layer is checked against.

## Consequences

- On 16 U.S.C. 1241 the editors have 5 passages where they had 6, and the first is the heading of
  subsection (a).
- The code fetched when the control is opened is 22,995 bytes minified before compression, from
  22,400, and its ceiling is 23,500 (`docs/js-budgets.json`).
- A reader does not see on the page which source the section's heading has. The table of sources
  by provision says it.

## Verified

`frontend/tests/layers.test.ts` builds the model of 16 U.S.C. 1241 with its first two spans
undisplayed. `frontend/tests/e2e/sources.spec.ts` checks in a browser that the article's number
and heading hold no mark, that every mark and every keyed mark is visible, and that the editors'
first step opens the card under the heading of subsection (a). Both browser tests fail on the code
before this change. Guide chapter 11 has the scenario `sources-step`.
