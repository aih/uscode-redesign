# ADR-0130 — A public law the Statutes at Large site does not hold is read from its Statute Compilation

**Status:** accepted (2026-12-23). Amends ADR-0101's collector.

**Related:** ADR-0101 (the packet and its statute text), ADR-0114 and ADR-0116 (which section of
an Act is read), ADR-0117 (a law's name), ADR-0129 (`method-4`).

## Context

The Statutes at Large site answers 404 for `/us/pl/99/499`, the Superfund Amendments and
Reauthorization Act of 1986: its volume gives the law the wrong Congress, and the reload that
corrects it has not run. Chapter 116 of Title 42, 18 sections, is title III of that Act, and 44
requests of chapters 82 and 103 had no text of it (BUILDLOG 180). A source the site has no record
of has no date, name or page in a layer, and the reader keys it by its number.

The site serves the House Office of the Legislative Counsel's Statute Compilations.
`/us/sComp/99/499` is that Act as amended through Pub. L. 116–92: its answer has `view:
"compiled"` and `law: {"identifier": "/us/pl/99/499", "loaded": false}`, and a section resolves
under it as under a law (`/us/sComp/99/499/s301` is served as
`/us/sComp/99/499/tIII/stA/s301`). BUILDLOG 180's reader read such sections by hand for the
findings of 42 U.S.C. 9604, 9611 and 9614.

## Decision

1. **`_compilation(law, fetcher)` in `provenance/collect.py` finds the compilation of a public
   law the site does not hold**: `/us/sComp/{congress}/{number}` for `/us/pl/{congress}/{number}`,
   where that answer names the law as its own and does not say the law is loaded. A law in another
   form, a loaded law and numbers that hold another Act's compilation give nothing.
2. **Where the site answers 404 for a cited provision, `_statute_text` reads the provision in
   the compilation** (`_compiled`). The reading is the one a law gets, with the same divisions,
   titles and numbers (ADR-0114, ADR-0116). The text keeps the address the Code cites it by, its
   `served` is the compilation's identifier, its label ends "as compiled with amendments through
   Pub. L. 116–92", and its kind is `compiled`. A compilation without the provision gives no
   text, and the packet says the site answered 404.
3. **A layer's source has `text: "none"` where its only text is compiled.** `usc-layer/1` and the
   reader are unchanged: `gpo` and `ocr` say which text of the Act as enacted was read.
4. **The law is named from its compilation.** Its record has the short titles the compilation
   lists, and `_act_name` reads the sentence in which the Act names itself from the compilation's
   first section. `act_name`, which `python -m provenance names` uses, does the same.
5. **A law the site has no record of takes the date the source credit prints for it**
   (`_credit_date`): the first date after the law's citation and before the next citation, or
   before the law the credit says added the section. A law named in a note alone has no date.
6. **`method-4` says what `compiled` text is**: the Act's own words, section numbers and headings,
   as later Acts amended them. A worker uses it to recognise the editors' changes, to give `orig`
   and to decide a heading; the credit and the notes say which Act supplied a word.

## Consequences

- The 18 requests of chapter 116 each hold their section of the Act. Their layers give 184 spans
  of the Act's on the basis `statute`, most of them headings, and 133 marks of the editors an
  `orig`. Pub. L. 99–499 has the date 1986-10-17 and the name "Superfund Amendments and
  Reauthorization Act of 1986" in them.
- Compiled text holds words of later Acts. A worker who took them for the Act's own would give
  them to the wrong Act where no note records the amendment; the notes of the 18 sections record
  each one, and their reviews confirmed 209 entries and disputed none.
- The requests of built sections that cite Pub. L. 99–499 read differently with this collector,
  and their layers stay as published. `python -m provenance names` gives those layers the Act's
  name when it is run with `--write`; it has not been.
- The compilation of an Act the site does hold is not read. Where the text of such an Act shows
  no headings (Pub. L. 93–288 in chapter 68, BUILDLOG 180), the packet is as before.
