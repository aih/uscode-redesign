---
layout: ../../layouts/GuideLayout.astro
title: Sources of the text
order: 11
summary: Which Act each passage of a section comes from, marked over the text when you ask for it, with the note each attribution rests on.
covers:
  routes: ["/app/sources"]
  adrs: [101, 103, 106, 107, 108, 110, 112, 114, 116, 117, 119, 121, 122, 123, 124, 126, 129, 130, 132, 133, 134, 140, 141]
---

The text of a section comes from the Act that enacted it, the Acts that amended it since, and the
Code's editors. The **Sources** view marks each passage of a section's text with the one it comes
from.

## Showing the sources

A section that has sources carries a **Sources** control under its heading, beside _Compare with…_.
Opening it marks the text, and its panel holds the options of what is marked and a link to the list
of sources. Closing it returns the page to the text alone. The list of sources is after the text,
under **List of sources**, and starts closed.

```scenario
id: sources-open
title: Mark a section's text with its sources
steps:
  - goto: /app/us/usc/t16/s1241
  - click: .lyrctl__summary
  - expect: { selector: "article.section-body mark.lyr--t1", contains: "the preservation of," }
  - expect: { selector: ".lyrctl__status", contains: "Sources shown: 4 sources of 16 U.S.C. 1241." }
```

The control is on a section page when the page shows the newest release point of its title and
sources have been published for that text.
[Sources of the text: coverage and method](/app/sources) lists the sections that have them.

The sources are fetched when the control or the list is first opened. The panel says _Loading
sources…_ until they arrive. If they do not arrive it says so and offers **Try again**.

<kbd>o</kbd> opens and closes the view from the keyboard. `?view=sources` in a page's address opens
it on arrival, and the address gains or loses that parameter as the view is opened and closed.

```scenario
id: sources-key
title: Open the Sources view from the keyboard
steps:
  - goto: /app/us/usc/t16/s1241
  - press: o
  - expect: { url: "view=sources" }
  - expect: { selector: "article.section-body mark.lyr--t1", visible: true }
```

The text on the page is the same with the view open or closed. The view checks the text against the
one its sources were prepared for, and when they differ it marks nothing and says _Sources are not
available for this version of the text._

## Sections that have sources

[Sources of the text: coverage and method](/app/sources) has a table with a row for each title of
the Code: the sections in force, the number of them that have sources, that number as a share, the
number whose sources were prepared for another text of the section, and the number with none. A
section in force is one the Code does not mark repealed, omitted, transferred or reserved. Each
title is counted at the newest release point the site holds it at.

A title's row opens the list of its sections, 200 to a page, in the title's order. Each row gives
the section's citation, its heading, and whether it has sources. The citation of a section that
has sources opens the section with its text marked. **Show** limits the list to the sections with
sources or to the sections without.

```scenario
id: sources-coverage
title: Find the sections of a title that have sources
steps:
  - goto: /app/sources
  - expect: { selector: ".srccov--titles tbody th", contains: "Title 16" }
  - click: ".srccov--titles tbody th a"
  - expect: { url: "/app/sources/16" }
  - expect: { selector: '.srccov--sections tr[data-state="current"] a[href*="view=sources"]', visible: true }
  - click: '.sortbar a:has-text("Without sources")'
  - expect: { url: "show=without" }
  - expect: { selector: '.srccov--sections tr[data-state="current"]', count: 0 }
```

A section whose sources were prepared for another text reads _For the text of_ and the release
point they were prepared for. Its page has no **Sources** control.

[`/api/v1/layers/sources/coverage`](/api/v1/layers/sources/coverage) gives the same counts, and
[chapter 8](/app/guide/08-api#layers) describes the routes.

## The marks

| Mark | Words |
| --- | --- |
| A tint and an underline. Each amending Act has its own tint and its own line: solid, double, dashed, and heavier forms of the three | Words a later Act supplied: inserted, substituted, added as a provision, or restated |
| A thin grey underline with no tint, shown when **Mark the words of** the enacting Act is ticked | Words of the Act that enacted the section |
| A grey tint and a dotted underline | Words the Code's editors supplied: the section number, headings an Act did not write, and references in the Code's form, such as "this chapter" where the Act says "this Act" |
| An Act's tint and a dotted underline | A change the editors made to carry out a law that did not amend the text, such as a transfer of functions |
| A dashed outline | Words whose source the Code's notes do not settle |
| A wavy red underline | Words at which the Code records an error in the statute, such as a footnote reading "So in original." |

A section amended by more than six Acts repeats the six pairs of tint and line, and each Act keeps
a key of its own. The marks keep their lines in a forced-colours mode and on paper.

The section's number and heading are printed in the page's heading and carry no mark. **Sources by
provision** lists their source in the section's own row.

**Print each source's key in the text** puts a short key before each passage: `1978` for an Act of
1978, `1976a` and `1976b` for two Acts of one year, `Ed.` for the editors. The browser keeps that
choice.

```scenario
id: sources-keys
title: Print each source's key before its passages
steps:
  - goto: /app/us/usc/t16/s1241?view=sources
  - click: '.srcs__option:has-text("key") input'
  - expect: { selector: "article.section-body.lyr-keys", visible: true }
```

## The list of sources

**List of sources**, after the section's text, opens and closes on its own, whether the text is
marked or not. **List of sources** in the control's panel opens it and moves to it.

```scenario
id: sources-list
title: Open the list of sources after the text
steps:
  - goto: /app/us/usc/t16/s1241
  - click: .lyrlist__summary
  - expect: { selector: ".srcs__item", count: 4 }
  - expect: { selector: "article.section-body mark.lyr", count: 0 }
```

The list gives the Act that enacted the section, each Act that amended it in order of date, and
the editors. A row gives the source's key and mark, its name, its title, its date and its Statutes
at Large citation. **The Act** opens that Act on the
[Statutes at Large site](https://statutes.linkedlegislation.org).

A section whose source credit cites the Revised Statutes lists them as a source, under the
citation the credit gives: `R.S. § 4807`, Revised Statutes, June 22, 1874. The Statutes at Large
site holds no text of the Revised Statutes, and that row has no link.
[24 U.S.C. 15](/app/us/usc/t24/s15?view=sources) is one.

A section whose source credit cites a joint resolution by its number (`May 28, 1908, No. 30`)
lists the resolution as a source, under its date and number: `Joint Res. of May 28, 1908, No. 30`,
with the page the credit gives. The Statutes at Large site holds no text of these resolutions, and
that row has no link. [2 U.S.C. 2001](/app/us/usc/t2/s2001?view=sources) is one.

An Act that a Codification note names as the one a provision's text was based on is listed as a
source, also where the source credit does not cite it.

An Act named in the source credit that none of the present words come from is listed last, with the
note that says what it did.

Pressing a source's name marks that source alone. Pressing it again marks every source.

```scenario
id: sources-one
title: Mark one Act's words alone
steps:
  - goto: /app/us/usc/t16/s1241?view=sources
  - click: .lyrlist__summary
  - click: ".srcs__item[data-source='pl-98-11'] .srcs__name"
  - expect: { selector: ".lyrlist__status", contains: "Marking Pub. L. 98–11 alone: 4 passages." }
  - expect: { selector: "article.section-body mark.lyr--t1", count: 0 }
```

The arrows beside a source's count of passages step through its passages. Each step scrolls to the
passage and opens its card. When the text is not marked, pressing a name or an arrow opens the
**Sources** control and marks it.

```scenario
id: sources-step
title: Step through the editors' passages
steps:
  - goto: /app/us/usc/t16/s1241
  - click: .lyrlist__summary
  - click: ".srcs__item[data-source='ed'] .srcs__go[aria-label^='Next']"
  - expect: { selector: ".lyrcard", contains: "1 of 5" }
  - expect: { selector: "article.section-body mark.lyr--at", inViewport: true }
```

**Sources by provision**, at the foot of the list, opens a table: one row for each provision of the
section, with the sources of its words and the notes they rest on.

```scenario
id: sources-table
title: Read the sources provision by provision
steps:
  - goto: /app/us/usc/t16/s1241
  - click: .lyrlist__summary
  - click: .srcs-table__summary
  - expect: { selector: "#sources-by-provision tbody tr", count: 4 }
```

## The card over a passage

Resting the pointer on a marked passage opens a card. Clicking or tapping the passage keeps the
card open until it is closed. On a narrow screen the card is a sheet at the foot of the window.

The card gives:

- the source. For an Act that is its citation, which is a link to the Act on the Statutes at Large
  site, with the Act's short title, date and Statutes at Large page under it. The short title is
  the one the Act gives itself in its first section or its last ("This Act may be cited as"). An
  Act that gives itself none there is shown by its citation, date and page: Pub. L. 104–208 on
  [8 U.S.C. 1225](/app/us/usc/t8/s1225?view=sources);
- for words of the Act that enacted the section, and for a change the editors made under a law, a
  sentence saying so;
- for the editors' words, the Act's words they stand in place of, where the editors replaced some;
- the paragraph of the section's notes that the attribution rests on, quoted, with a link to the
  notes;
- for a noted error, the footnote or note that records it;
- the passage's place among its source's passages, with **Previous** and **Next**.

```scenario
id: sources-card
title: Read where a passage comes from
steps:
  - goto: /app/us/usc/t16/s1241?view=sources
  - hover: article.section-body mark.lyr--t1
  - expect: { selector: ".lyrcard", contains: "National Parks and Recreation Act of 1978" }
  - expect: { selector: ".lyrcard__quote", contains: "inserted “the preservation of,”" }
```

The pointer can move from the passage into the card. <kbd>Esc</kbd> closes the card, and returns
the keyboard to the control that opened it. A cross reference inside a marked passage keeps its own
preview.

## How the sources are found

[The method](/app/sources#method) is on the coverage page: what is read for a section, the steps
from the Code's text to a published file, the rules that decide which source a passage has, and
the limitations.

A section of an appendix title is named by its law, since each law in the appendix numbers its
sections from 1: `Pub. L. 96–456, § 1 (18 U.S.C. App.)`.

The sources are prepared for one stored version of a section. A release point that changes a
section, in its text or in a note, gives it a new version, and the control is absent from the
page until sources are published for that version. Where the new version has the text,
footnotes, heading, source credit and Amendments, Codification, References in Text, Transfer of
Functions and Change of Name notes of the version before, the sources of the version before are
published for it unchanged. Where one of those differs, the section's sources are prepared
again, as they are for a section a release point adds. The site is checked each day for
sections in either state.

## The data

A section's sources are one file, a _layer_ over its text: the spans of the text in order, each
with its source, and the notes they point to. The API serves it, and
[chapter 8](/app/guide/08-api#layers) describes the routes.
