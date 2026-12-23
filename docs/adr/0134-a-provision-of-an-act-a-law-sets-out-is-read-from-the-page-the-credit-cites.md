# ADR-0134 — A provision of an Act a law sets out is read from the page the credit cites

**Status:** accepted (2026-12-23). Amends ADR-0101's collector, ADR-0114 and ADR-0116.

**Related:** ADR-0114 (a section read in the division the Code names), ADR-0116 (the Act text
read for a section), ADR-0133 (`method-5`); the Statutes at Large site's ADR-0020 (a printed page
served as the slice between its markers).

## Context

The Code cites a provision of an Act that a section of a law enacts by reference or sets out with
the provision in square brackets: `Pub. L. 106–398, § 1 [div. C, title XXXVI, § 3602]`,
`Pub. L. 105–277, div. A, § 101(f) [title VIII, § 405(b)]`. The reference's target carries both
paths (`/us/pl/106/398/s1/dC/tXXXVI/s3602`, `/us/pl/105/277/dA/s101/f/tVIII/s405/b`), and the credit
prints the page the law begins on and then the page of the provision (`114 Stat. 1654,
1654A–495`).

The Statutes at Large site holds such a provision in one of three ways.

- **Under an address of its own that no route serves.** The units of a bill a law enacts by
  reference are stored as `/us/stat/114/1654A–1/dC/tXXXVI/s3602`, from GPO's `<appendix>`. The
  law's own address answers 404 for the provision, and a lookup by section number under
  `/us/pl/106/398` answers 500. Pub. L. 106–113, 106–377, 106–398, 106–553 and 106–554.
- **Under an address several provisions of the law share.** Volumes 1 to 116 are vendor OCR, and
  an omnibus law in them is flat: `/us/pl/105/277/s101` and the sections below it are held
  several times, and the site serves the first. Pub. L. 98–473, 104–208 and 105–277. The
  collector took the start of § 101 as the text of every provision under it.
- **At its own address.** Pub. L. 99–591 and 100–202 are nested as printed
  (`/us/pl/99/591/s101/h/tI/s116`).

The packets of 44 sections of Title 42 have the line "not in this law as enacted" for
`Pub. L. 106–398, § 1 [div. C, title XXXVI, § 3602]` and its neighbours (BUILDLOG 184). In Titles
16, 25, 33, 43 and 54 at 119-154, 179 references in the source credits of 165 sections are of
this form. Counted once for each law a section cites: Pub. L. 105–277 in 58 sections, 104–208
and 106–554 in 27 each, 106–113 in 13, and ten other laws in 54.

The site serves a printed page at `/us/stat/{volume}/{page}`, the page as printed in lower case
with its EN DASH (`/us/stat/114/1654a–495`): the page's text, the units on it with `is_section`
and `num`, and `unit_on_page`, the unit the top of the page is in.

## Decision

1. **A reference names a set-out provision** when its words have a bracket that opens on `div.`,
   `title`, `subtitle`, `part`, `ch.` or `§`, and its target has a level after a section
   (`_set_out` in `provenance/collect.py`). `§ 2[(1)]`, where the editors supply a designation,
   is not one.
2. **The site's answer at the target is taken when it is that provision**: a section, resolved
   exactly, by an alias or by a prefix, whose identifier ends with the bracket's path
   (`_served_there`). Pub. L. 99–591 and 100–202 are read as before.
3. **Otherwise the provision is read from the pages the credit prints for it** (`_on_pages`).
   `_read_credit` keeps, for each reference to a law, the pages printed after it. They are tried
   from the last. On a page that lists a section whose number is the bracket's, the text runs
   from that number (`Sec. 405.`, `SEC. 3602.`) to the next section's. A section that runs on
   from the page before is read back to its number, at most `PAGES_BACK` (3) pages; a section
   that runs past the page is read on while the next page begins in the same unit, at most
   `PAGES_READ` (6) pages and the text's limit of characters. The label ends with the page:
   `Pub. L. 105–277, div. A, § 101(f) [title VIII, § 405(b)] (112 Stat. 2681–417)`.
4. **Where the bracket names no section, or no page shows it, the text is the last page the
   credit prints, whole**, and the label ends `the page as printed`. That needs two printed
   pages, since one alone is the page the law begins on. With no such page the provision has no
   statute text, and the packet says "in an Act the law sets out, and no page is cited for it" or
   "…and the pages the credit cites do not show it".
5. **A note's reference to the same provision takes the credit's pages.** A reference outside
   the credit (`Pub. L. 105–277, § 101(f) [title VIII, § 405(b)(1)]` in an Amendments note) is
   matched to the credit's by the outer section and the bracket's section.
6. **A reference that is not of this form is read as before**, and so is the section-number
   rule of ADR-0114.
7. **The layers of the 44 sections of Title 42 stay as published.**

## Consequences

- The collector asks the site for one to ten pages where it asked for one provision.
- A text read from pages is `ocr` in volumes 1 to 116 and holds the page's running head where the
  section crosses a page.
- A page as printed holds other provisions. `method-5` says what the label means (ADR-0133).
- The requests of sections with such a reference differ from those an earlier collector wrote.
  The other requests differ in their prompt alone.
- The Statutes at Large site's 500 for a section number under `/us/pl/106/398`, its unserved
  `/us/stat/…` unit identifiers and the later occurrences of a shared identifier are as they
  were. A site that served them would be read at decision 2.

## Addendum (2026-12-23): a provision the Code renumbers in brackets

A source credit writes `Pub. L. 102–488, § 2(4)[(3)]`: the Act's own designator, then the
editors' in brackets. The Code's reference for it ends `/s2/4/s3`, an address the Statutes at
Large site does not hold. `_enacted_at` in `provenance/collect.py` reads such a reference at
the address before the bracketed designator, `/us/pl/102/488/s2/4`. `Pub. L. 102–587, title V,
§ 5206[(1)]` is read the same way. Four requests of `t16-02` changed.
