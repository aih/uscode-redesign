# ADR-0115 — More's groups are sub-menus, and the header holds every footer link

**Status:** accepted (2026-12-06). Amends ADR-0061 and ADR-0064.

**Related:** ADR-0058 (the menus as `<details>`), ADR-0061 (Titles and More), ADR-0063 (the
footer's four groups), ADR-0064 (the sheet below 64em).

## Context

The footer has twelve links in four groups (ADR-0063). The header reached seven of them: Titles,
Release points, Classification tables, User guide, API docs, Keyboard shortcuts and About. Search
guide, Source XML (OLRC), Design system, Version-change data and Accessibility were in the footer
alone.

More's panel listed its rows under three labels (Reference, Help, Display) with the Accounts row
last: ten rows of 44px at 1280px, and the same ten in the sheet below 64em. Five more rows in the
same arrangement is fifteen rows, about 750px with the labels, against a panel whose height is
capped at `100vh - 8rem`.

## Decision

1. **More holds four sub-menus: Reference, Help, Developers and Site.** Each is a
   `<details class="navsub">` in More's panel, closed until its summary is activated. Display (the
   two switches) and the Accounts row stay rows of the panel.

   | Sub-menu | Rows |
   |---|---|
   | Reference | Release points, Classification tables, Downloads |
   | Help | User guide, Search guide, Keyboard shortcuts, the install row (ADR-0081) |
   | Developers | API documentation, Source XML (OLRC), Design system, Version-change data |
   | Site | About, Accessibility |

   The footer's "Titles" is the Titles menu's "All titles". "API docs" is renamed "API
   documentation", the footer's label.
2. **A sub-menu opens in the flow of the panel**, under its summary, at every width. More's panel
   is still `position: absolute` from 64em, so the page under it does not move.
3. **One sub-menu is open at a time.** A sub-menu carries `data-navmenu`, and `SiteHeader`'s
   script already closes every open menu that does not contain the one being opened. The same
   script gives: Escape closes the open sub-menu and focuses its summary, and a second Escape
   closes More; opening More, or the sheet, closes any sub-menu left open.
4. **The sheet below 64em lists the four summaries** where it listed More's rows: Titles, My
   Provisions, Reference, Help, Developers, Site, the Display switches, Accounts. This replaces
   ADR-0064's sheet, in which More's rows were in the open.
5. **The accessibility matrix keeps its sixteen states.** `more-menu-open` opens the Developers
   sub-menu and `menus-open` opens Reference in the sheet, since a closed sub-menu's rows are not
   rendered.

## Consequences

- More's panel is seven rows and the Display label closed (four summaries, two switches,
  Accounts), and eleven rows with Developers open.
- A row that was one activation from More is two: User guide, Keyboard shortcuts, About, API
  documentation, Release points, Classification tables, Downloads. Below 64em the same rows were
  on the sheet and are now behind one summary.
- `frontend/tests/e2e/chrome.spec.ts` asserts that every `href` in `.footnav` is also in
  `.usa-nav__primary`.
- The summary's row is 44px, `box-sizing: border-box`, and `.navsub::details-content` joins the
  rule that restores `border-box` under a `<details>` (ADR-0058's first trap).
