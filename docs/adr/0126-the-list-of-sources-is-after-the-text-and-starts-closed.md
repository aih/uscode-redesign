# ADR-0126 — The list of sources is after the text and starts closed

**Status:** accepted (2026-12-17). Amends ADR-0103.

**Related:** ADR-0103 (the Sources view), ADR-0107 (the card), ADR-0112 (undisplayed words).

## Context

ADR-0103 put the legend in the panel of the **Sources** control, under the section's heading. On
16 U.S.C. 1241 the panel held four sources, three options and two links, and pushed the section's
text a screen down; a section with a dozen amending Acts pushed it further. Ari asked on
2026-12-17 for the list of sources to start collapsed, and suggested putting it at the foot of the
page with one toggle for the list and one for the marks in the text.

## Decision

1. **The control under the heading marks the text.** Its panel holds the options of what is marked
   (the enacting Act's words, the editors' words, keys in the text), **About these marks**, and a
   **List of sources** link. `?view=sources` and the key `o` act on it, as before.
2. **The list is a disclosure of its own after the article**, `details.lyrlist#sources-list`
   (`LayerList.astro`), closed on every page load. Its panel holds the sources, each with its
   steps through its passages, and **Sources by provision**, which ADR-0103 put after the text on
   its own and showed only while the view was open.
3. **Either disclosure fetches the layer when it is first opened.** `LayerControl.astro`'s inline
   script runs both, with a live region and **Try again** in each. The view (`layers/view.ts`) draws
   the list and the options when it starts, and the marks when the control is open.
4. **An action in the list that needs the marks opens the control.** Pressing a source's name or a
   step marks the text first, through `Mount.open()`.
5. **On paper** the list and the table print, open, when the text is marked, and the control does
   not print.

## Consequences

- The section route's inline script is 53,970 bytes, from 53,484, and its ceiling is 54,500
  (`docs/js-budgets.json`). The code fetched when a control is opened is 23,141 bytes minified,
  under its ceiling of 23,500.
- The list's open state is not in the address and is not kept.
- A reader who has the list open and the control closed sees the list's summaries, which say
  "Its words are not marked" of the enacting Act, while nothing is marked.

## Verified

`frontend/tests/e2e/sources.spec.ts`: the list follows the article and is closed with the text
marked; opening it after the marks fetches nothing again and marks nothing; opened first it fetches
the layer, and a step from it opens the control, marks the text and opens the card; the panel's
link opens it. Guide chapter 11 has the scenario `sources-list`, and `sources-one`, `sources-step`
and `sources-table` open the list first. The axe states `sources-card` and `sources-keys` open it.
