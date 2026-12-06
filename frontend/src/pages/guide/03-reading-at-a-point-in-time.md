---
layout: ../../layouts/GuideLayout.astro
title: Reading at a point in time
order: 3
summary: Release points, how to ask for one, and what every page tells you about the text you are looking at.
covers:
  routes: ["/app/releases"]
  adrs: [18, 36, 44, 45, 56, 82, 83, 85, 87, 91, 94, 95, 104, 109]
---

The Code is republished in full at a **release point**, named for the last public law it includes —
`119-99`, `118-22u1`, `119-102not101`. As of July 2026, the OLRC has published 382 release points; this site has loaded text at 381: the release point at 114-219u1 is not available on the OLRC site. Individual titles are also missing at two other release points: at 113-21, the first release point, no files exist for the five appendix titles or for Titles 34, 52 and 54, which entered the Code after 2013; and 113-36 lists the Title 18 Appendix as affected while publishing no file for it. \
\
A request for a title at a release point where it is missing is answered from the prior release point available, and the response names that release point in served_from.

## Finding a specific release point

**By release point**, when you know which one you want:

```scenario
id: release-pin
title: Read a section as it stood at a named release point
demo: true
demoOrder: 50
steps:
  - goto: /app/us/usc/t16/s45f?release=119-99
    caption: Add ?release= to any address to read it as it stood at that release point.
  - expect: { selector: ".releasebar__rp", contains: "119-99" }
    caption: The page names the release point it answered from.
```

**By date:** `?date=MM/DD/YYYY` resolves to the latest
release point whose currency date is on or before the date you asked for.

```scenario
id: date-resolves
title: A date resolves to the release point in force then
demo: true
demoOrder: 60
steps:
  - goto: /app/us/usc/t16/s45f?date=07/12/2026
    caption: Or ask by date, and the site finds the release point in force then.
  - expect: { selector: ".releasebar__rp", contains: "119-102not101" }
    caption: 12 July 2026 resolves to release point 119-102not101.
```

**By neither**, which is the default: an address with no `?release=` and no `?date=` answers with
the newest release point this site holds, and follows new ones as they are loaded.

Each page that shows a provision carries all three search options as controls, in the bar under the navigation.
The bar names the release point the page currently displayed — **Release point 119-99** — and that name is
the control: open it for a **Release point** menu whose first entry is *Newest — follows new
releases*, and an **As of date** box. The bar stays on screen as you read, and both are reachable
from any scroll position. Both keep the provision you are reading: switching release on
`/app/us/usc/t16/s45f/c/5` returns `(c)(5)` at the release point you chose.

The switcher opens and closes by clicking its summary. `Esc` does not close it.

The **Release point** menu is rebuilt at most every five minutes. A release point loaded within the
last few minutes may not be listed yet. Typing its label into the address as `?release=` reaches
it immediately, and the release point a page is reading is always read fresh — the menu is the only
thing on that schedule. `/app/releases` lists all release points.

```scenario
id: switch-keeps-provision
title: Switching release point keeps the provision you were reading
demo: true
demoOrder: 65
steps:
  - goto: /app/us/usc/t16/s45f/c/5?release=119-99
    caption: Reading subsection (c)(5) of § 45f, pinned to release point 119-99.
  - click: .rpswitch__summary
    caption: The bar names the release point you are reading, and opens the ways to change it.
  - select: { selector: "#release", value: "119-102not101" }
    caption: Choose a different release point.
  - click: "form:has(#release) button[type=submit]"
    caption: The address keeps the provision, and changes the release point.
  - expect: { url: "/app/us/usc/t16/s45f/c/5?release=119-102not101" }
    caption: Still (c)(5), now at release point 119-102not101.
```

## Links on a page

A page at a release point or a date carries that release point on its links: the breadcrumb, the
previous and next links, the chapter list, each cross reference and its preview, and the entries of
a table of contents. A page asked for by date carries the release point the date resolved to.

```scenario
id: links-keep-the-release-point
title: Links on a page at a release point stay at that release point
steps:
  - goto: /app/us/usc/t16/s45f?release=119-99
  - click: ".neighbors a[rel=next]"
  - expect: { url: "/app/us/usc/t16/s45g?release=119-99" }
```

A page with neither has links with neither, and each one opens at the newest release point of its
title.

```scenario
id: links-follow-the-newest
title: Links on a page with no release point name none
steps:
  - goto: /app/us/usc/t16/s45f
  - expect: { selector: "a[href*='release=']", count: 0 }
```

The link the copy column copies and the URL printed after a cross reference name the release point
of the text on every page.

## Information about each section

The following information is shown in one band above the section:

**The release point and its date**.

**Whether it is the newest.** A page pinned to an older release point and a page showing the law in
force are otherwise identical. The band says `newest`, or `not the newest` with a link to the
current text.

```scenario
id: not-newest-is-marked
title: An older release point is marked as such
steps:
  - goto: /app/us/usc/t16/s45f?release=119-99
  - expect: { selector: ".releasebar__older", contains: "not the newest" }
```

**The caveat, on a `not` release point.** A label like `119-102not101` means *current through Public
Law 119-102, except 119-101*. The date alone would tell you the text is current through 12 July
2026, and it is not quite: one law enacted before then is not in it.

```scenario
id: not-label-caveat
title: A "not" release point says which law it is missing
steps:
  - goto: /app/us/usc/t16/s45f?release=119-102not101
  - expect: { selector: ".releasebar__caveat", contains: "except" }
```

**Where the text is from.** Not every release point is separately stored. If you ask for one
that is not, the text comes from the newest release point at or before it, and that is noted on the page.

**A title assembled from the classification tables.** A title at a release point can be built
from the sections the classification tables classify that release point's new laws to, instead
of from the title's file: those sections are fetched as the Code publishes them, and every other
section keeps its text from the title's previous release point. On such a title the page says
which of the two the section is: fetched for the public laws it names, or carried from the
previous release point, with that release point's date. The API returns the same sentence in
`note`, the previous release point in `assembled_from`, and the laws in `fetched_for`. When the
title's file is loaded for that release point, it replaces the assembled title.

**A section that has left the Code.** A section can stop appearing at a release point without
being marked repealed: it was renumbered, transferred, or a range of repealed sections was re-cut.
Asking for one at a release point that does not contain it shows its text from the most recent
release point that does, under a warning naming both release points. The warning links to the
title at the most recent release point, which is where its current status is. The API answers the
same request with `absent_from` set and the sentence in `note`; a release point from before the
section existed is still a 404.

```scenario
id: section-absent-falls-back
title: A renumbered section shows its last text, with a warning
data: corpus
steps:
  - goto: /app/us/usc/t14/s1
  - expect: { selector: "[data-absent-from]", contains: "is not in release point" }
  - expect: { selector: "[data-absent-from]", contains: "most recent release point that contains it" }
  - expect: { selector: "main", contains: "Establishment of Coast Guard" }
```

The [version history](/app/versions/us/usc/t16/s45f) and [redline](/app/diff/us/usc/t16/s45f?from=119-99&to=119-102not101)
pages carry no release band. The first spans each release point at which the section changed; the
second is compares text from two points in time.

## Release points and site currency

[Release points](/app/releases) lists all of them, newest first, with the date each is current
through and which titles it changed. Titles the OLRC changed but this site does not hold are greyed with a dagger.

```scenario
id: releases-list
title: See every release point and what each one changed
steps:
  - goto: /app/releases
  - expect: { selector: "main", contains: "119-99" }
```

The site checks uscode.house.gov for a new release point once a day, at 06:41 UTC, and loads a
release point the OLRC has published as current at the next check. The OLRC's list of prior
release points begins at 119-73not60 (January 23, 2026). A release point on that list that this
site does not hold is loaded at the next check, in its place in the list, including one dated
before the newest release point loaded here. Release points the OLRC no longer lists are not
loaded.

The release point list also says when the site last looked for a new release point. When everything
is current it names the public law uscode.house.gov says the Code is current through — *“Up to date
through Public Law 119-136 (10/22/2026). Checked uscode.house.gov 3 hours ago.”* A public law that
changes no title of the Code gets no release point, so that law can be later than the newest release
point; the line then adds *“Public Law 119-137 did not change any Code title.”* It is a plain line when everything is current and a warning
when it is not, including when the last check **failed**. When uscode.house.gov answered the check
with its maintenance notice, the warning says that the official site is under maintenance and quotes
the notice. The API answers the same question at `/api/v1/status`, where `under_maintenance` is
`true` in that case.

The header shows the newest release point this site has loaded and the date it is current through,
under the site's name: *Current through 07/12/2026 · 119-102not101*. Below 480 pixels wide it reads
*Through 07/12/2026 · 119-102not101*, and below 360 pixels *07/12/2026 · 119-102not101*. A release
point label longer than 13 characters may not fit on that line, and is then left off it. The footer of every page states the same release
point and date, the day the site last checked uscode.house.gov, and a link to the release point
list, and starts with the warning when there is one. On a page pinned to a release point, which a
browser may keep for a year, the header and footer read the release point, its date and the day of
the last check from `/api/v1/status` once the page loads, so a copy reopened from the browser's cache
states the site's currency as it is now. The front page shows the same facts above the
example citation, with the caveat of a `not` release point.

```scenario
id: site-currency
title: The header, the footer and the front page state the newest release point loaded
steps:
  - goto: /app/
  - expect: { selector: "header .dateline", contains: "Current through 07/12/2026" }
  - expect: { selector: "footer [data-site-currency]", contains: "Newest release point loaded" }
  - expect: { selector: ".sitecurrency-panel", contains: "current through 07/12/2026" }
```

A title that a release point changed and this site has not finished loading is a warning on the
same line — *“Title 42 at release point 119-102 is not loaded here yet.”* Pages of that title are
served from the release point before it, and each one says so in its release band. The API lists
the pairs under `corpus.unloaded_titles` and `corpus.incomplete_loads`.

## A note on caching

A page you pinned with `?release=` can be cached forever. The text at a named release point does
not change. A page without a release point, or one asked for by `?date=`, is cached briefly and
revalidated, since new release points may change the value of the provision retrieved by date.

## A shared limit on pinned pages

Pages at a named release point or date share one limit across all readers on the deployed site: a
section, chapter or title with `?release=` or `?date=`, every comparison, and a version history
between two dates. It allows a burst of 120 and refills at two a second. When it is used up, those
pages answer `429` with a `Retry-After` header and a link to the same provision at the newest release
point, which is not limited.

A page whose `?release=` names the newest release point of its title is not counted.
