# ADR-0107 — The Sources card links its Act by name, a key is a full year, and no share of the text is shown

**Status:** accepted (2026-12-06). Amends ADR-0103.

**Related:** ADR-0103 (the Sources view), ADR-0053 (the design page).

## Context

ADR-0103's card over a passage had a sentence on the passage's kind under the Act's line, and a
link reading **The Act** at its foot. A source's key was an apostrophe and two digits of its year
(`’74`). The legend gave each source's part of the section's text as a percentage. On 2026-12-06
Ari, reading the card on the deployed site, asked for the sentence "Words a later Act supplied."
and the percentages to go, for the Act's name at the top of the card to be the link, and whether
the short year was needed.

## Decision

1. **A key is the four digits of the Act's year**: `1974`, and `1976a`, `1976b` for two Acts of one
   year. It is printed before a passage when keys are asked for, on the source's sample in the
   legend, on the card and in the table of sources by provision. An Act with no date keeps its
   number (`94–9`). `Ed.` and `?` are unchanged.
2. **The Act's name at the top of the card is the link to the Act** on the Statutes at Large site,
   in a new tab. The card has no other link to the Act. The editors' card and the card of words not
   determined have no link.
3. **The card has a sentence on a passage's kind for two kinds**: words of the Act that enacted
   the section, and a change the editors made to carry out a law. A card for an amending Act's
   words, the editors' words or words not determined names its source and has no such sentence.
   `Card.kind` is null for those.
4. **No share of the text is computed or shown.** `SourceEntry.share` and `percent()` are removed.
   A legend row gives a source's title, date and Statutes at Large citation.

The legend keeps its **The Act** link beside a source's name, because the name there is the
button that marks that source alone.

An Act of 1890 and an Act of 1990 both had the key `’90`, with `a` and `b` after it where one
section had both.

The code fetched when the control is opened is 22,400 bytes minified before compression, from
22,751 (`docs/verification/js-bytes.json`).

## Costs

- A key is two characters longer in the text (`1974` for `’74`).
- A card for an amending Act's words says what kind of passage it is only through its mark and
  the legend.
