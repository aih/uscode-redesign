# ADR-0110 — An appendix section is cited by its law, and the Revised Statutes are a source

**Status:** accepted (2026-12-06). Amends ADR-0101's packet and ADR-0102's set descriptor.

**Related:** ADR-0101 (the source layer, its packet and its closed list of sources), ADR-0102
(sets and their descriptors), ADR-0106 (a run answered in a session), ADR-0108 (the third
prompts).

## Context

The plan's sequence of titles continues after Title 27 with Title 18 Appendix (26 sections) and
Title 24 (59 sections in force). Each has a case the pipeline did not hold.

**Title 18 Appendix.** It holds two laws, the Interstate Agreement on Detainers Act
(Pub. L. 91–538) and the Classified Information Procedures Act (Pub. L. 96–456), and each numbers
its sections from 1. Their identifiers are `/us/usc/t18a/pl/91/538/s1` and
`/us/usc/t18a/pl/96/456/s1`. `collect` wrote a packet's citation as the title and the section
number, `18a U.S.C. 1` for both. `/api/v1/citation` resolves no section of an appendix title, and
a descriptor's `sections` were citations. The title's root, `/us/usc/t18a`, answers 404 on the
API, so its sections were listed with `/api/v1/search?q=title:18a&sort=citation`.

**Title 24.** The source credit of five sections cites the Revised Statutes: 24 U.S.C. 6
(`R.S. § 4813`), 14, 15, 16 and 17. The Code prints that citation as words with no reference, so
the list of sources left it out. For 24 U.S.C. 15, 16 and 17 the list held the Code's editors
alone, and the method gives every provision a law as its base.

## Decision

1. **A section of an appendix title is cited by its law.** `citation_of` in
   `provenance/collect.py` writes `Pub. L. 96–456, § 1 (18 U.S.C. App.)` for an identifier of the
   form `/us/usc/t{N}a/pl/{congress}/{law}/s{n}`, and `Act of May 18, 1917, ch. 15, § 212
   (50 U.S.C. App.)` for the form `/us/usc/t{N}a/act/{date}/ch{n}/s{n}`. Every other section keeps
   `20 U.S.C. 1681`. The citation is the packet's, the layer's `citation`, the manifest member's,
   and what the Sources view reads out.
2. **A descriptor lists a section by a citation or by an identifier that begins `/us/usc/`.**
   `collect` already took either. `t18a.json` lists identifiers. `check-answer` takes the
   identifier in the citation's place.
3. **The Revised Statutes are a source where the credit cites them.** `_revised_statutes` reads
   `R.S. § 4807` or `R.S. §§ 2289, 2290` from the credit's text and adds one source: id `rs`,
   kind `law`, the credit's citation as its label and in `cited`, title `Revised Statutes`,
   enacted `1874-06-22`, no `href`, and statute text `none` with the reason. It stands in the
   list where the credit names it, before the Acts the credit names after it. A layer writes a
   law's `href` only when it has one. The reader shows such a source with its name unlinked and
   the key `1874`.
4. **The prompts are unchanged**: `method-3`, `attribute-3`, `review-3`. The source appears in a
   packet's SOURCES as `rs | R.S. § 4807 | 1874-06-22 | Revised Statutes | in the credit`.
5. **The sets `t18a` and `t24`** were built in the session with `run --set ID --session`
   (ADR-0106) by `claude-opus-5-5` workers, and their files are in `provenance/store`.
   - `t18a`: 26 attribution answers, 26 reviews, 63 entries confirmed, none disputed, none
     missed. 26 of 26 sections passed.
   - `t24`: 59 attribution answers, 59 reviews, 4 sections returned once (24 U.S.C. 225f, 411,
     420 and 422) and reviewed again, 402 entries confirmed in the reviews that stand. 59 of 59
     sections passed.
   - 24 U.S.C. 15, 16 and 17 have the Revised Statutes as their base. 24 U.S.C. 6 has the Act of
     Mar. 3, 1899, ch. 421, and 24 U.S.C. 14 the Act of Mar. 4, 1913, ch. 148, each of which
     restated the section of the Revised Statutes, with no note on what it changed.

## Costs

- **No text of the Revised Statutes is read.** A section based on them rests on the source credit
  alone, and a change the editors made to their words is not marked unless a note states it.
- **The Acts a Codification note says a section of the Revised Statutes was derived from are not
  sources.** 24 U.S.C. 15 names the acts of 1811 and 1832 in its note, and its words are marked
  as the Revised Statutes'.
- **The Federal Rules of Criminal Procedure, which Title 18 Appendix also prints, have no
  layers.** They are court rules under `/us/usc/t18a/courtRules/`, with no sections.
- **An appendix title's sections are listed from search**, since its root answers 404 on the API.
- **The 85 layers were read by the reviewing workers and not by a person.**
