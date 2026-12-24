---
layout: ../../layouts/GuideLayout.astro
title: Sources of the text
order: 11
summary: Which Act each passage of a section comes from, marked over the text when you ask for it, with the note each attribution rests on.
covers:
  routes: []
  adrs: [101, 103, 106, 107, 108, 110, 112, 114, 116, 117, 119, 121, 122, 123, 124, 126, 129, 130, 132, 133, 134, 141]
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
sources have been published for that text. Sections that have them:

- [16 U.S.C. 1241](/app/us/usc/t16/s1241?view=sources);
- 20 U.S.C. chapter 38, sections [1681](/app/us/usc/t20/s1681?view=sources) to 1689;
- 42 U.S.C. [2000d](/app/us/usc/t42/s2000d?view=sources) to 2000d–7, and
  [2000e–2](/app/us/usc/t42/s2000e%E2%80%932?view=sources);
- 15 U.S.C. [1](/app/us/usc/t15/s1?view=sources) to 7;
- [47 U.S.C. 230](/app/us/usc/t47/s230?view=sources),
  [52 U.S.C. 10301](/app/us/usc/t52/s10301?view=sources) and
  [29 U.S.C. 206](/app/us/usc/t29/s206?view=sources);
- Title 27, the sections in force, from
  [27 U.S.C. 121](/app/us/usc/t27/s121?view=sources) to 219a;
- Title 18 Appendix: the Interstate Agreement on Detainers Act, sections
  [1](/app/us/usc/t18a/pl/91/538/s1?view=sources) to 9, and the Classified Information Procedures
  Act, sections [1](/app/us/usc/t18a/pl/96/456/s1?view=sources) to 16;
- Title 24, the sections in force, from
  [24 U.S.C. 6](/app/us/usc/t24/s6?view=sources) to 423;
- Title 52, the sections in force, from
  [52 U.S.C. 10101](/app/us/usc/t52/s10101?view=sources) to 30146;
- Title 45, the sections in force, from
  [45 U.S.C. 51](/app/us/usc/t45/s51?view=sources) to 1347;
- Title 8, the sections in force, from
  [8 U.S.C. 1101](/app/us/usc/t8/s1101?view=sources) to 1815;
- Title 47, the sections in force, from
  [47 U.S.C. 9](/app/us/usc/t47/s9?view=sources) to 1754;
- Title 30, the sections in force, from
  [30 U.S.C. 1](/app/us/usc/t30/s1?view=sources) to 2006;
- Title 29, the sections in force, from
  [29 U.S.C. 1](/app/us/usc/t29/s1?view=sources) to 3361;
- Title 34, the sections in force, from
  [34 U.S.C. 10101](/app/us/usc/t34/s10101?view=sources) to 61101;
- Title 19, the sections in force other than 1202, from
  [19 U.S.C. 1](/app/us/usc/t19/s1?view=sources) to 4732;
- Title 42, the sections in force, from
  [42 U.S.C. 26](/app/us/usc/t42/s26?view=sources) to 19531;
- Title 50, the sections in force, from
  [50 U.S.C. 1](/app/us/usc/t50/s1?view=sources) to 4852;
- Title 2, the sections in force, from
  [2 U.S.C. 1](/app/us/usc/t2/s1?view=sources) to 6654;
- Title 48, the sections in force, from
  [48 U.S.C. 50e](/app/us/usc/t48/s50e?view=sources) to 2241;
- Title 15, chapters 14A, 14B, 95 and 97, the sections in force other than 636, 637, 638 and 644,
  from [15 U.S.C. 631](/app/us/usc/t15/s631?view=sources) to 7110;
- Title 6, the sections in force, from
  [6 U.S.C. 101](/app/us/usc/t6/s101?view=sources) to 1534;
- Title 1, the sections in force, from
  [1 U.S.C. 1](/app/us/usc/t1/s1?view=sources) to 213;
- Title 9, the sections in force, from
  [9 U.S.C. 1](/app/us/usc/t9/s1?view=sources) to 402;
- Title 4, the sections in force, from
  [4 U.S.C. 1](/app/us/usc/t4/s1?view=sources) to 146;
- Title 35, the sections in force, from
  [35 U.S.C. 1](/app/us/usc/t35/s1?view=sources) to 390;
- Title 3, the sections in force, from
  [3 U.S.C. 1](/app/us/usc/t3/s1?view=sources) to 471;
- Title 17, the sections in force, from
  [17 U.S.C. 101](/app/us/usc/t17/s101?view=sources) to 1511;
- Title 5, the sections in force, from
  [5 U.S.C. 101](/app/us/usc/t5/s101?view=sources) to 13146;
- Title 54, the sections in force, from
  [54 U.S.C. 100101](/app/us/usc/t54/s100101?view=sources) to 320303;
- Title 16, the sections in force other than 616, from
  [16 U.S.C. 1a–7b](/app/us/usc/t16/s1a%E2%80%937b?view=sources) to 8574;
- Title 33, the sections in force, from
  [33 U.S.C. 1](/app/us/usc/t33/s1?view=sources) to 4282;
- Title 43, the sections in force, from
  [43 U.S.C. 2](/app/us/usc/t43/s2?view=sources) to 3208;
- Title 25, the sections in force other than 5807, from
  [25 U.S.C. 1](/app/us/usc/t25/s1?view=sources) to 5903;
- Title 21, the sections in force, from
  [21 U.S.C. 16](/app/us/usc/t21/s16?view=sources) to 2404;
- Title 20, the sections in force outside chapter 38, from
  [20 U.S.C. 41](/app/us/usc/t20/s41?view=sources) to 10013;
- Title 12, the sections in force, from
  [12 U.S.C. 1](/app/us/usc/t12/s1?view=sources) to 5916;
- Title 26, the sections in force, from
  [26 U.S.C. 1](/app/us/usc/t26/s1?view=sources) to 9834;
- Title 15, the other sections in force, from
  [15 U.S.C. 7a](/app/us/usc/t15/s7a?view=sources) to 9901;
- Title 7, the sections in force, from
  [7 U.S.C. 1](/app/us/usc/t7/s1?view=sources) to 9206;
- Title 22, the sections in force, from
  [22 U.S.C. 211a](/app/us/usc/t22/s211a?view=sources) to 10817;
- Title 11, the sections in force, from
  [11 U.S.C. 101](/app/us/usc/t11/s101?view=sources) to 1532;
- Title 28, the sections in force, from
  [28 U.S.C. 1](/app/us/usc/t28/s1?view=sources) to 5001;
- Title 18, the sections in force, from
  [18 U.S.C. 2](/app/us/usc/t18/s2?view=sources) to 6005.

[`/api/v1/layers`](/api/v1/layers) lists the sets of sections that have sources.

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

1. The text attributed is the text of the newest release point.
2. A passage goes to the Act whose words it now is. A provision that a later Act restated in full
   goes to the restating Act for all of its words, including words the earlier text also had: one
   the Code's note says the Act amended "generally", or one the Act reprinted "to read as follows"
   with no note on what it changed.
3. Where the Code's note lists the separate changes an Act made to a provision, each passage keeps
   its own source, also where the Act reprinted the whole provision "to read as follows". In
   [52 U.S.C. 10301](/app/us/usc/t52/s10301?view=sources) the words of 1965 are marked as the
   1965 Act’s, and the words the 1975 and 1982 Acts put in are marked as theirs.
4. The section's source credit and the Code's notes decide each attribution. The text of an Act is
   used to find a passage and to recognise the editors' words.
5. The Act's text is treated as authoritative when it comes from GPO's public law files, which
   begin with the 113th Congress, or from volume 117 of the Statutes at Large or later. Earlier
   text on the Statutes at Large site is read from page images, and a difference between it and
   the Code is not recorded as a change.
6. A heading is the Act's where the Act's text carries it word for word and the editors'
   otherwise: a heading that leaves out "the" of the Act's heading is the editors'. The section
   number is the editors'.
7. Where the Code notes an error in the statute, the words keep their source and carry the
   error mark.
8. Words whose source the notes do not settle are marked as not determined.
9. The Revised Statutes are the source of a section's words where the source credit cites them
   first and no later Act in the credit restated the section.
10. An Act's section is read in the division of the Act that the Code cites. Where the Statutes at
    Large site does not show which of several sections of that number is the one cited, no text of
    the Act is used for it.
11. The Act text read for a section is the section as the Act enacted or added it. Where one
    provision of an Act sets out several sections in quoted text, the text is the one section the
    Code section is, with the heading the Act prints above its number. Where the source credit gives the number a section had when it was enacted
    (`§ 413, formerly § 412`), the text is the section of that number. A section the source credit
    names in a list (`§§ 308(g)(8)(D), 384`) is read like the first. In a title enacted as positive
    law the section is read under its number in the Code, also where the Act sets the title out
    without quotation marks.
12. Where the Statutes at Large site holds no text of a public law and holds its Statute
    Compilation, the Act's words are read from the compilation, which prints the Act with its
    later amendments carried out. The source credit and the notes decide which Act supplied each
    word. The sections of Title 42, chapter 116, are read that way: in
    [42 U.S.C. 11001](/app/us/usc/t42/s11001?view=sources) "October 17, 1986" is the editors' for
    the Act's "the date of the enactment of this title".
13. A section whose text is over 12,000 words is read in parts of at most 6,000 words, cut
    between its provisions. Each part is read with the paragraphs of the notes that bear on its
    provisions and the Act texts those paragraphs cite, and the parts' attributions are joined
    into the section's one layer. The 25 such sections of Title 42 are read that way:
    [42 U.S.C. 1395ww](/app/us/usc/t42/s1395ww?view=sources) in 12 parts.
14. Where the Code leaves out words of an Act and puts none in their place, the words on either
    side keep their source: "title 5" where the Act reads "title 5, United States Code" is the
    Act's.
15. Where the Code cites a provision of an Act that a law enacts by reference or sets out
    (`Pub. L. 106–398, § 1 [div. C, title XXXVI, § 3602]`), the provision is read from the page
    of the Statutes at Large that the source credit cites for it (`114 Stat. 1654A–495`).

The view does not test the Code's editorial decisions.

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
