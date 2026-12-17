# ADR-0128 — A back-to-top button after one window height

**Status:** accepted (2026-12-17).

**Related:** ADR-0055 (the keyboard map, `t`), ADR-0046 (the per-route script budget), ADR-0079
(safe-area insets).

## Context

`t` goes to the top of the page's content (`#main`) from the keyboard, and the section bar's number
links there on a section page. A reader with a pointer or a touch screen on any other page, or one
who does not know the shortcut, had no control for it. Ari asked on 2026-12-17 for an unobtrusive
button that appears after more than a page of scrolling and says that `t` does the same.

## Decision

1. **`BackToTop.astro` is a `<button>` in `Base`, fixed at the bottom right**, rendered `hidden`.
   Its accessible name is "Back to top"; `aria-keyshortcuts="t"` and the `title` "Back to top
   (keyboard shortcut: t)" name the key. From 40em it shows an arrow, "Top" and the key `t` in a
   `<kbd>`; below 40em the arrow alone, in a 44px box.
2. **`KeyboardNav`'s inline script drives it.** A click runs the action `t` runs (`goTo(#main)`:
   smooth scroll and focus on the content). The script removes `hidden` while `scrollY` is more than
   `innerHeight` and puts it back otherwise, on `scroll` (passive) and `resize`. The behaviour
   lives beside the key's, and the button has no script of its own.
3. **Colours are measured pairs**: `--ink` on `--panel`, `--field` under the pointer, an `--edge`
   border, the `--target-edge` focus ring. It sits under `.keysay` (z-index 60) and under every card
   and sheet, inside the safe-area insets, and does not print.

## Consequences

- Every route's inline script grows by 285 bytes. Eighteen ceilings in `docs/js-budgets.json` rise
  by 500 bytes under the file's rule (measured plus 200, rounded up to 500): the plain routes
  23,000 → 23,500, `/app/diff` and `/app/login` 24,500 → 25,000, `/app/settings` 27,500 → 28,000.
  The section route measures 54,276 bytes under its 54,500.
- Without scripting the button is never shown.
- On a phone the button covers a 44px corner of the text while it is shown.

## Verified

Guide chapter 2's scenario `back-to-top` scrolls a section page to its footer, finds the button,
presses it, and finds focus on `#main`, the section's heading on screen and the button hidden again; `back-to-top-hidden` finds it hidden
on arrival. The axe state `back-to-top-shown` scans the section page with the button on screen.
