---
layout: ../../layouts/GuideLayout.astro
title: Checking this site
order: 9
summary: How to verify that what you are reading is what the OLRC published, and what this site does not guarantee.
covers:
  routes: ["/app/design", "/app/data/version-changes", "/app/accessibility", "/app/verify"]
  adrs: [7, 13, 39, 42, 53, 76, 111, 127]
---

This chapter is how to check the text on this site against the official sources.

## Follow any page back to its source

Every section page names the release point its text came from and links to the OLRC file it was
parsed from. `?format=xml` on the API returns the stored fragment as published — the source USLM
verbatim, not a re-serialisation — which compares byte for byte against what the OLRC put out.

Every ingest also writes a provenance manifest: the source URL, the download timestamp, the sha256
of the zip, and per-title element counts. Anyone can re-download the same zip and confirm the hash.

## Check a copy of a section

Every section has a text fingerprint: `sha256:` followed by the SHA-256 digest of the section's
canonical text under the `usc-text-v1` profile of
[verify-law-doc](https://github.com/aih/verify-law-doc). The canonical text is the section's number,
heading and text, without the source credit and the notes, with quotation marks, dashes and runs of
white space each written one way. Two copies with the same words and punctuation have the same
fingerprint, whatever their line breaks or quotation marks.

A section page prints the fingerprint under the text, after **Cite this exact text**, with a
**Check a copy** link. The API returns it as `text_fingerprint` in a section's JSON.

```scenario
id: verify-fingerprint-on-section
title: A section page prints its text fingerprint
steps:
  - goto: /app/us/usc/t16/s791a
  - expect:
      selector: "[data-text-fingerprint]"
      contains: "sha256:"
```

[/app/verify](/app/verify) takes a paste of a section's text or of its USLM XML. The page computes
the fingerprint in the browser and lists every section and range of release points with that text.
A paste that starts with a tag is read as XML. From a section's **Check a copy** link, or after a
citation is entered in **Compare with a section**, the page also says whether the paste matches that
section. The paste stays in the browser; the lookup sends only the fingerprint.

```scenario
id: verify-a-copy
title: A copy of a section's text matches the section
steps:
  - goto: /app/verify?section=%2Fus%2Fusc%2Ft16%2Fs791a
  - fill:
      selector: "#verify-text"
      value: "§ 791a. Short title\n\nThis chapter may be cited as the \"Federal Power Act\"."
  - click: "form[data-verify] button[type=submit]"
  - expect:
      selector: ".verify__verdict"
      contains: "Match."
  - expect:
      selector: ".verify__matches"
      contains: "16 U.S.C. § 791a"
```

A copy that differs in a word has a different fingerprint, and no section matches it.

```scenario
id: verify-a-changed-copy
title: A changed copy matches no section
steps:
  - goto: /app/verify
  - fill:
      selector: "#verify-text"
      value: "§ 791a. Short title This chapter may be cited as the \"Federal Water Power Act\"."
  - click: "form[data-verify] button[type=submit]"
  - expect:
      selector: ".verify__matches"
      contains: "No section this site holds has this text"
```

The same lookup is `GET /api/v1/fingerprints/{fingerprint}`. To compute a fingerprint without the
site, install verify-law-doc and run `python -m verify_law_doc fingerprint --xml section.xml`, or the
same command without `--xml` for a text file.

A fingerprint covers the section's text and nothing around it. A footnote marker copied from the
page is not part of the canonical text, so a copy that includes one does not match.

## What the numbers mean

The corpus is 3,153 title-releases across 58 titles and 381 loaded release points: 65,938 distinct
sections, 5,466,652 (section, release) pairs, stored as 489,738 texts.

The Code republishes every title at every release point whether or not anything in it changed, so
about 91% of those pairs are republications of text that already existed. Each is stored once and
pointed at by every release point that publishes it, which is what makes the corpus 27 GB.

The deduplication is done on the text with the `@id` guids stripped out. Guids regenerate at every
release point by design, so hashing the raw XML dedupes nothing: of 5,095 Title 16 sections between
two adjacent release points, zero were byte-identical and 5,093 were identical once the guids were
removed.

A deduplicated fragment carries the guids of the release point where its text first appeared. The
guid the site resolves for a `(provision, release point)` pair is still correct; the guids *inside*
a shared fragment belong to that first release.

## Automated verification

`make verify --deep` independently recounts every title-release against the source XML. It has been
run over the whole corpus: **3,153 of 3,153 title-versions recounted, 0 source mismatches, 0
incomplete loads.** The result is committed to the repository as a file.

The six count mismatches it does report are the source publishing several elements under one
identifier at one release point. The reader [shows every occurrence](/app/guide/02-reading).

## Accessibility

The reader is scanned against WCAG 2.2 Level AA on every push. The scan covers every route in a
declared matrix at three widths — 320, 375 and 1280 pixels — in both themes, once with forced
colours, and in seventeen interactive states, among them a citation preview opened by keyboard, the
keyboard shortcut list and the command palette open as dialogs, the release switcher and the site
menus open, and the Sources view with a card open. The results are committed to the repository as
a file.

Violations that are known and not yet fixed are listed with the task that owns each. The list
holds the Swagger UI and ReDoc pages, which carry violations from the bundles the site vendors.

A further check walks backward through each control on a section page and a chapter's table of
contents with Shift+Tab, at 375, 700 and 1280 pixels, and fails if a focused control is entirely
hidden under the sticky header.

Colour is checked separately, since a scan only sees the pages it is pointed at. Every pair of
colours the design defines — text on its background, a link, a form control's edge, the focus ring —
is computed in both themes and committed as a file. Text meets 4.5:1 and controls and focus rings
meet 3:1; dividers are reported without being held to a ratio, and the numbers are in the file
either way.

Status badges do not rely on colour. A repealed section says "repealed", and each status is drawn
with a different border, so the distinction survives a monochrome print. The site also honours the
system's high-contrast and reduced-motion settings.

Two further checks run at the same time: every page in the screenshot set must lay out without
scrolling sideways at 320 pixels, and again at 1280 pixels with the page zoomed to 200%.

A text-spacing check sets the line height to 1.5, letter spacing to 0.12 em, word spacing to 0.16
em and paragraph spacing to 2 em on eleven pages at 320 and 1280 pixels, and fails if a page then
scrolls sideways or cuts off text. The scan also compares each control's visible label with its
accessible name.

Automated scanning answers about half of WCAG 2.2 AA. It does not see focus order, reading
sequence, or whether a live region announces. Those are checked by people using screen readers,
voice control and magnification, following a written protocol of five tasks in the repository's
`docs/a11y/manual-protocol.md`.

The [accessibility statement](/app/accessibility) says which standard the site meets, how it is
tested, the known exceptions, and how to report a barrier. It is linked from the footer.

## The design system page

[/app/design](/app/design) opens with how the design system relates to the U.S. Web Design
System and how the reader is tested for accessibility, then shows every part the reader is built
from on one page: the two
typefaces and the roles they are used in, the reading measure, the colour palette, the focus ring,
the status badges, the navigation chrome — breadcrumb, chapter rail, section bar, neighbour cards,
release switcher and release context band — the section contents panel and the keyboard shortcut
list, the version timeline, the redline, the statutory text with its copy control, the two reading
densities, the print layout, a search result row, and each message the site can show when it cannot
answer — no results, a rate-limited preview, a citation that parses and names nothing, and a
release point that answered for another.

Each specimen is the component itself, given specimen data. The page reaches no data of its own.
The provision it shows is under title 0, which the Office of the Law Revision Counsel does not
publish: its citations resolve to nothing and its words are not law.

The colour table on that page computes its ratios in your browser, from the colours the page has
resolved, and is correct in whichever theme you are reading. Switching the theme with the control
in the header recomputes it. The same pairs are computed from the stylesheet by
`scripts/contrast.py` and committed as a file; the two are compared in the browser test suite.

```scenario
id: design-system-contrast
title: The design page reports contrast for the colours it is painted with
steps:
  - goto: /app/design
  - expect:
      selector: "[data-pairs]"
      contains: "--ink"
  - expect:
      selector: "[data-pairs]"
      contains: "pass"
  - expect:
      selector: ".status-tag--vacated"
      contains: "vacated"
```

An unrecognised status is the last of those steps. A status this site does not know keeps the plain
badge and prints its own word. The set of statuses is not fixed: the source may publish one this
site has never seen.

## What changed between two versions of a section

The version history distinguishes an amendment to the statutory text from a change to the notes
around it and from a change that touched neither. [/app/data/version-changes](/app/data/version-changes)
describes how that distinction is made, which Public Law a change of text is attributed to, and
what the whole corpus contains once every transition has been classified: 489,738 change rows over
423,800 transitions, and 30,250 attributions to a Public Law.

The per-title table lists all 56 titles that have change rows, and can be ordered by title, by
change rows, by text changes or by the share of text changes attributed to a statute. The order is
in the address, so a sorted table can be linked to. The rows sum to the corpus totals shown above
them.

Two limits are stated on the page. Attribution reaches 49.25% of text changes, because the
classification tables begin at the 104th Congress and a provision last amended before then has no
row to match. And 77,596 transitions are marked concurrent, where the release points a change
spans cannot be pinned down and the attribution that depends on them is unreliable.

The figures come from a committed file rather than from the database, so the page reads the same on
any copy of this site. The file is the one `python -m ingest version-changes --report` writes, and
the browser test suite fails when the page's copy has drifted from it.

```scenario
id: version-change-data
title: The version-change data page reconciles its titles to the corpus
steps:
  - goto: /app/data/version-changes
  - expect:
      selector: ".vdata--titles tfoot"
      contains: "489,738"
  - expect:
      selector: ".vdata--titles tbody tr"
      count: 56
```

## Limitations

- **The site claims no accessibility conformance yet.** The known defects are listed above.
- **It is not official.** For the official text or the official currency of a title, go to
  [uscode.house.gov](https://uscode.house.gov/).
- **Structural history is not versioned.** The text is versioned at every release point; however, the hierarchy
  around it — which chapter a section sits in — is held as the newest loaded view.
- **The corpus stops where the OLRC's electronic publication does**, in July 2013.
- **Two titles' appendix sections are unreachable by a flat citation**, as described in
  [Reading the Code](/app/guide/02-reading).

## Built in the open

The source, every design decision, and a session-by-session build log are public at
[github.com/aih/uscode-redesign](https://github.com/aih/uscode-redesign). The decisions are
individually written up as ADRs, and the code is MIT-licensed.
