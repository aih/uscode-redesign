# ADR-0109 — A page's links follow its address, and a pin to the newest release point is outside the shared budget

**Status:** accepted (2026-12-06). Amends ADR-0104.

**Related:** ADR-0104 (the shared budget for pinned reader pages), ADR-0018 (a pinned page is
cached for a year), ADR-0033 (the copied link), ADR-0045 (the release list per title), ADR-0054
(the printed cross reference).

## Context

On 2026-12-06, the day ADR-0104 was deployed, Ari reported `429` while moving between sections as
a reader.

ADR-0104 counts a reader page as pinned when its address has `?release=` or `?date=`, and says
"Pages that follow the newest release point stay outside it." The section and table-of-contents
page (`frontend/src/pages/us/usc/[...identifier].astro`) set `selected` to the release point that
answered, `served_from.label`, and passed it to every link it built: the breadcrumb, the section
bar's previous, up and next, the keyboard map, the chapter rail, the previous and next cards, each
cross reference in the text and its hover card, and each entry of a table of contents. A page asked
for with no release point therefore linked to `…?release=119-102not101`. The second page of a visit
was a pinned request, and every page after it, in the same bucket as a crawl of the release-point
axis.

`render()` already took `release: null` and `tests/uslm.test.ts` already had "omits the release
when the page is not pinned to one". No page passed null.

The same links had a second effect. Each title has its own newest loaded release point: on
2026-12-06 title 20 answered at 119-121 and title 42 at 119-149. A cross reference from a title 20
page to 42 U.S.C. 2000d carried `?release=119-121` and opened title 42 as of 119-121.

## Decision

1. **A page's links carry a release point when its address named a release point or a date, and
   none otherwise** (`linkRelease` in `frontend/src/lib/pinned.ts`). On a page asked for with
   neither, these are built without one: the breadcrumb, the section bar's steps, the keyboard
   map, the chapter rail, the previous and next cards, cross references and the address each hover
   card is fetched from, a table of contents' entries, the Source XML and JSON links, and the
   citation URL printed at the foot of the page. A page asked for with `?release=` or `?date=`
   carries the release point that answered on all of them, as before.
2. **What states or records the text keeps its release point on every page**: the release band,
   the print header, the link the copy column copies (ADR-0033), and the URL printed after a cross
   reference (`RenderOptions.printRelease`, ADR-0054).
3. **The hover card follows the same rule** (`frontend/src/pages/preview/[...identifier].ts`): its
   "Open full section" link and the references inside it carry a release point when the card's
   own address did.
4. **A request whose only pin is `?release=` naming the newest release point its title is loaded
   at does not draw on the shared budget** (`NewestReleases` in `lib/pinned.ts`, called from
   `middleware.ts`). It is the page the unpinned address shows. The newest release point of a title
   is the head of `cachedReleases(title)`, the list the section page already keeps per title per
   corpus generation (ADR-0045), so the two agree on which release point is newest. The middleware
   waits at most 500 ms for a list; one that is late or fails counts as unknown, the request draws
   on the budget, and the title is not asked for again for 30 seconds. A title is one or two digits
   and an optional letter, which bounds the lists a caller can make the middleware ask for at
   2,673.
5. The budget's size, and everything else it counts, are as ADR-0104 set them: a page at an older
   release point, a page asked for by date, every `/app/diff/…`, and `/app/versions/…` with
   `?from=`.

## Consequences

- Moving between sections from a page that follows the newest release point makes no pinned
  request. A cross reference from one title to another opens the other title at its own newest
  release point.
- A crawler that follows links from current pages now requests unpinned addresses, which ADR-0104
  never limited, where it requested `?release=<newest>` and was shed past the budget. How many of
  the crawl's pinned requests named a newest release point is not measured here; the edge log is
  not readable from this session. The budget still bounds the release-point axis.
- A reader at an older release point, at a date, or comparing two release points shares the
  budget with a crawl, as ADR-0104 records.
- A page served before this change keeps its pinned links. A pinned page is cached for a year
  (ADR-0018), and an unpinned one for five minutes. Those links are outside the budget while their
  release point is the title's newest and inside it after a newer one is loaded. The same holds for
  a copied link and for a guid address, which redirects to a pinned one.
- A page reached by a link from a current page is cached for five minutes, as an unpinned page
  is, where the pinned address it used to reach was cached for a year.
- The middleware makes one `releases` request per title per corpus generation when no page has
  asked for that title's list first, and such a request can wait up to 500 ms.
- A cross reference on a page at a named release point still carries that page's release point
  into another title.
