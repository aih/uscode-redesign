"""Step 1, collect: everything known about one section, with no model call.

A packet holds the section's text stream cut into segments, its source credit,
the notes that bear on where its words come from, the closed list of sources
the credit and the notes name, and the text of each cited provision as the
Statutes at Large site serves it.

The section comes from the site's own API and the statute text from the
Statutes at Large site's. Both are read over HTTPS and cached on disk.
"""

from __future__ import annotations

import hashlib
import os
import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from lxml import etree

from ingest.parser import parser_for_fragment
from ingest.records import Apparatus, Reference
from ingest.uslm2 import Uslm2Parser
from provenance.http import Fetcher, quote
from provenance.packet import SectionText, section_text, squeeze

CODE_API = os.environ.get("LAYERS_CODE_API", "https://uscode.linkedlegislation.org/api/v1")
STATUTES_API = os.environ.get("LAYERS_STATUTES_API", "https://statutes.linkedlegislation.org/api/v1")

#: Notes whose paragraphs say where words came from or why they differ from the
#: Act. Every other note goes to the model as its heading alone.
NOTE_TOPICS = frozenset(
    {"amendments", "codification", "referencesInText", "transferOfFunctions", "changeOfName"}
)

#: The most characters of one cited provision a packet carries.
STATUTE_CHARS = 12_000

#: The most characters of the section's own text a packet carries: a provision
#: of the law the source credit says enacted or added the section, or the
#: section as a cited provision sets it out in quoted text.
SECTION_CHARS = 60_000

#: The most sections a law has for the sections it sets out to be read, where
#: the Code cites a section the law does not have as its own.
SETTING_OUT = 3

#: The most sections a law has for each to be read for a section of a title of
#: the Code that the law enacted, where the credit cites the law by a page
#: alone and the page lists no section of the title (ADR-0142).
ENACTING = 6

#: The element names of an Act's XML on the Statutes at Large site, which is
#: USLM 2.x: the parser's vocabulary (architecture rule 2).
ACT = Uslm2Parser.elements

#: GPO's own text begins with the 113th Congress in the public-law files and
#: with volume 117 of the Statutes at Large. Earlier volumes are a vendor's
#: conversion of the scanned page (ADR-0101).
FIRST_GPO_VOLUME = 117

EDITORS = "ed"

#: The Revised Statutes, where a source credit cites them: `R.S. § 4807`,
#: `R.S. §§ 2289, 2290`. Congress enacted them on June 22, 1874. The Code
#: prints the citation as words, with no reference to follow, and the Statutes
#: at Large site serves no text of them.
REVISED_STATUTES = "rs"
REVISED_STATUTES_ENACTED = "1874-06-22"
_REVISED = re.compile(r"R\.S\. §§? ?\d+[A-Za-z]?(?:(?:, and |, | and | to |–|-)\d+[A-Za-z]?)*")

#: A joint resolution that a source credit cites by its number: `May 28, 1908,
#: No. 30`, `Nov. 12, 1903, P. Res. No. 1`, `Joint Res. No. 9, Jan. 27, 1894`.
#: The Code prints it as a date and words, with a reference for its page
#: alone, and the Statutes at Large site holds no law on that page.
_RESOLUTION_DATE = r"(?:Jan\.|Feb\.|Mar\.|Apr\.|May|June|July|Aug\.|Sept\.|Oct\.|Nov\.|Dec\.) \d{1,2}, \d{4}"
_RESOLUTION = re.compile(
    rf"Joint Res\. No\. (?P<lead>\d+), (?P<after>{_RESOLUTION_DATE})"
    rf"|(?P<before>{_RESOLUTION_DATE}), (?:P\. Res\. )?No\. (?P<tail>\d+)"
)
_RESOLUTION_PAGE = re.compile(r"\d+ Stat\. \d+")

#: A Codification note's sentence on text that came from another section:
#: "The text of subsec. (j) of section 1252 of this title, which was
#: redesignated as subsec. (i) of this section by Pub. L. 104–208, § 306(a)(1),
#: was based on section 242(j) of act June 27, 1952, ch. 477, …, as added Sept.
#: 13, 1994, Pub. L. 103–322, title II, § 20301(a), 108 Stat. 1823."
_BASED_ON = re.compile(r"\bbased on\b")

#: The most parts of one law whose lists of sections are read to find a section.
PARTS_READ = 120

#: The words of a source credit between a law and the pages it is printed on:
#: `, div. C, title III, §§ 305(a)(3), 306(a)(1), 328(a)(1), Sept. 30, 1996, `.
_CREDIT_DIVISION = re.compile(r"div\. ([A-Z]+|\d+)")
_CREDIT_TITLE = re.compile(r"title ([IVXLCDM]+|\d+)")
_CREDIT_SECTIONS = re.compile(r"§§? ?(.+)")
_CREDIT_NUMBER = re.compile(r"\d+[A-Za-z]*(?:[–-]\d+[A-Za-z]*)?(?=\(|$)")
_CREDIT_DATE = re.compile(r"(?:Jan|Feb|Mar|Apr|May|June|July|Aug|Sept|Oct|Nov|Dec)\b")
#: What follows a section's number: `(a)(1)`.
_CREDIT_BELOW = re.compile(r"(?:\([0-9A-Za-z]+\))*")
#: The number a section was enacted under: `§ 413, formerly § 412, Aug. 3, 1977`.
_CREDIT_FORMER = re.compile(r"formerly §§? ?(\d+[A-Za-z]*)((?:\([0-9A-Za-z]+\))*)")

#: The number a section of a title enacted as positive law had in the title
#: when it was enacted, where the credit's first citation ends with it and
#: the credit says the section was renumbered: `June 25, 1948, ch. 646, 62
#: Stat. 948, § 1746; renumbered § 1745, May 24, 1949`.
_CREDIT_ENACTED_AS = re.compile(r"\d+ Stat\. [0-9A-Z–-]+, § ?(\d+[A-Za-z]*(?:[–-]\d+[A-Za-z]*)?)$")
#: `§ 240, as added Pub. L. 104–208`: the law that follows put the section in.
_AS_ADDED = re.compile(r"\bas added\b")
#: A public law as a credit prints it, with the space some credits have after the dash: `Pub. L. 89– 554`.
_LAW_IN_WORDS = re.compile(r"Pub\. L\. (\d+)[–-]\s*(\d+)")
#: A date as a source credit prints it after a law's citation.
_CREDIT_DAY = re.compile(_RESOLUTION_DATE)
#: Where the words a credit gives one law end: the next citation, or the law that added the section.
_CREDIT_NEXT = re.compile(r";|\bas added\b|Pub\. L\. ")
#: A public law, whose Statute Compilation the Statutes at Large site names by the same two numbers.
_PUBLIC_LAW = re.compile(r"^/us/pl/(\d+)/(\d+)$")
#: The levels of a law above a section, as a source credit prints them.
_PART_WORDS = (("st", "subtitle"), ("ch", "ch."), ("pt", "part"), ("d", "div."), ("t", "title"))

#: A reference to a provision of an Act that a section of the law enacts or
#: sets out prints that provision in brackets: `Pub. L. 106–398, § 1 [div. C,
#: title XXXVI, § 3602]`, `Pub. L. 105–277, div. A, § 101(f) [title VIII, §
#: 405(b)]`. `§ 2[(1)]` is a designation the editors supply and is not one.
_SUPPLIED = re.compile(r"[\d)]\[\((\w+)\)\]$")
_SET_OUT_WORDS = re.compile(r"\[(?:div\.|title|subtitle|part|ch\.|§)")
#: A section as a part of a reference's path, and a level of an Act as one.
_SECTION_PART = re.compile(r"s\d[^/]*$")
_LEVEL_PART = re.compile(r"(?:d(?:[A-Z]+|\d+)|t(?:[IVXLCDM]+|\d+)|st[A-Z]+|pt[A-Z0-9]+|ch\d+[A-Za-z]?|s\d[^/]*)$")
#: A page of the Statutes at Large as a credit's reference names it, whatever its label.
_STAT_PAGE = re.compile(r"^/us/stat/(\d+[A-Za-z]?)/[^/]+$")
#: A page as a credit prints it after the first: `3009–41`, `1654A–495`, `1848`.
_PAGE_LABEL = re.compile(r"[A-Z]?\d+[A-Z]?(?:[–-][A-Z]?\d+)?$")
#: The number a page's label ends with.
_PAGE_NUMBER = re.compile(r"\d+$")
#: Where a section begins in a page's text, by its number, and where any does.
#: A section an amendment quotes begins after a quotation mark and is not one.
_SECTION_MARK = r"(?<![“\"‘(])\b(?:SEC\.|Sec\.|SECTION) ?%s\."
_NEXT_SECTION = re.compile(r"(?<![“\"‘(])\b(?:SEC|Sec)\. ?(\d+[A-Za-z]*)\.")
#: The most pages read for one provision, and the most read back to find where its section begins.
PAGES_READ = 6
PAGES_BACK = 3

_LAW = re.compile(r"^/us/(?:pl/\d+/\d+|act/\d{4}-\d{2}-\d{2}/ch\d+[a-z]?)(?=/|$)", re.IGNORECASE)
_PAGE = re.compile(r"^/us/stat/(\d+[A-Za-z]?)/([A-Za-z]?\d+(?:-[A-Za-z]?\d+)?)$")
#: The volume of a citation to the Statutes at Large: `72` in `72 Stat. 177`.
_VOLUME = re.compile(r"(\d+[A-Za-z]?) Stat\. ")
_SECTION = re.compile(r"/s[^/]+")
#: A section of an appendix title: the title, then the law it is a section of.
_APPENDIX = re.compile(
    r"^/us/usc/t(\d+)a/(pl/\d+/\d+|act/\d{4}-\d{2}-\d{2}/ch\d+[a-z]?)/s[^/]+$", re.IGNORECASE
)
_MONTHS = "Jan. Feb. Mar. Apr. May June July Aug. Sept. Oct. Nov. Dec.".split()


@dataclass(frozen=True)
class StatuteText:
    href: str
    """The provision as the Code cites it."""

    served: str | None
    """The identifier the Statutes at Large site answered with."""

    label: str
    kind: str
    """`gpo` for GPO's own text, `ocr` for a conversion of the scanned page,
    `compiled` for the provision as a Statute Compilation prints it with later
    amendments carried out, `none` when there is no text to show."""

    text: str
    truncated: bool = False
    why: str | None = None
    """For `none`: what the site said instead."""


@dataclass(frozen=True)
class Source:
    id: str
    kind: str
    """`law` or `editors`."""

    label: str
    href: str | None = None
    enacted: str | None = None
    title: str | None = None
    """The first short title the Statutes at Large site lists for the law, as
    a request prints it."""

    name: str | None = None
    """The short title the law gives itself, which a layer writes as the
    source's `title`. See `_act_name`."""

    stat: str | None = None
    in_credit: bool = True
    cited: tuple[str, ...] = ()
    texts: tuple[StatuteText, ...] = ()

    @property
    def year(self) -> int | None:
        return int(self.enacted[:4]) if self.enacted else None


@dataclass(frozen=True)
class Note:
    key: str
    """`N1`, `N2`, … over the section's notes; a paragraph is `N2.1`."""

    index: int
    topic: str | None
    heading: str | None
    paragraphs: tuple[str, ...]
    full: bool
    """Whether the paragraphs go to the model, or the heading alone."""

    cites: tuple[tuple[tuple[str, str], ...], ...] = ()
    """For each paragraph, its references: (the identifier of what one names,
    its words in the paragraph)."""


@dataclass(frozen=True)
class Part:
    """One part of a section that is asked in parts (ADR-0132). `parts.split`
    makes it."""

    number: int
    of: int
    segments: frozenset[str]
    """The keys of the segments the part holds."""

    provisions: frozenset[str]
    """The keys of the blocks an answer for the part may give a base: the
    provisions in the part, and the ones that contain them."""

    says: str
    """What a request says about the part, before the text."""

    left_out: frozenset[str] = frozenset()
    """The note paragraphs a request for the part leaves out (`N4.17`)."""

    years: tuple[tuple[str, str], ...] = ()
    """(a paragraph, the year it falls under) for a paragraph given after the
    one that opens its year was left out."""

    texts_left_out: frozenset[tuple[str, str]] = frozenset()
    """(a source's id, a statute text's `href`) for each text a request for
    the part leaves out."""


@dataclass(frozen=True)
class Packet:
    identifier: str
    citation: str
    heading: str
    release: str
    content_hash: str
    status: str | None
    xml: str
    section: SectionText
    credit: str
    sources: tuple[Source, ...]
    notes: tuple[Note, ...]
    warnings: tuple[str, ...] = field(default=())
    part: Part | None = None
    """Set where the packet is one part of a section asked in parts."""

    def source(self, source_id: str) -> Source | None:
        for source in self.sources:
            if source.id == source_id:
                return source
        return None

    def note_paragraph(self, pointer: str) -> str | None:
        """The text at `N2.1`, or `None`."""
        match = re.fullmatch(r"N(\d+)\.(\d+)", pointer)
        if not match:
            return None
        number, paragraph = int(match.group(1)), int(match.group(2))
        for note in self.notes:
            if note.key == f"N{number}" and 1 <= paragraph <= len(note.paragraphs):
                return note.paragraphs[paragraph - 1]
        return None

    def input_hash(self) -> str:
        """What a stored model answer is keyed by, with the prompt and the model."""
        digest = hashlib.sha256()
        digest.update(self.content_hash.encode())
        for source in self.sources:
            digest.update(f"\x1e{source.id}".encode())
            for text in source.texts:
                digest.update(f"\x1f{text.href}\x1f{text.kind}\x1f{text.text}".encode())
        return digest.hexdigest()


class CollectError(RuntimeError):
    pass


def law_of(href: str) -> str | None:
    """`/us/pl/92/318/tIX/s901` → `/us/pl/92/318`; `None` when not a law's provision."""
    match = _LAW.match(href)
    return match.group(0) if match else None


def source_id(law: str) -> str:
    """`/us/pl/92/318` → `pl-92-318`; `/us/act/1890-07-02/ch647` → `act-1890-07-02-ch647`."""
    return law.removeprefix("/us/").replace("/", "-")


def law_label(law: str) -> str:
    parts = law.split("/")
    if parts[2] == "pl":
        return f"Pub. L. {parts[3]}–{parts[4]}"
    enacted = date.fromisoformat(parts[3])
    return f"Act of {_MONTHS[enacted.month - 1]} {enacted.day}, {enacted.year}, ch. {parts[4][2:]}"


def citation_of(identifier: str, title: str, num: str | None) -> str:
    """`20 U.S.C. 1681`. An appendix title numbers the sections of each of its
    laws from 1, so a section there is cited by its law:
    `Pub. L. 96–456, § 1 (18 U.S.C. App.)`."""
    number = _number(num)
    appendix = _APPENDIX.match(identifier)
    if appendix:
        return f"{law_label('/us/' + appendix.group(2))}, § {number} ({appendix.group(1)} U.S.C. App.)"
    return f"{title} U.S.C. {number}"


def _number(num: str | None) -> str:
    """A section's number as the Code prints it: `106A` for `§ 106A.`"""
    return squeeze(num or "").strip("§. ")


def _positive_law(title: str, fetcher: Fetcher) -> bool:
    """Whether the Code site lists the title as enacted as positive law."""
    answer = fetcher.get(CODE_API.rstrip("/") + "/titles")
    if answer.status != 200 or not isinstance(answer.body, list):
        raise CollectError(f"the Code site answered {answer.status} for its list of titles")
    return any(str(listed.get("num")) == str(title) and bool(listed.get("is_positive_law")) for listed in answer.body)


@dataclass(frozen=True)
class Reading:
    """A section as the Code site serves it at one release point, read for a
    packet: everything a packet holds but its sources."""

    identifier: str
    title: str
    num: str | None
    heading: str | None
    release: str
    content_hash: str
    status: str | None
    xml: str
    section: SectionText
    apparatus: Apparatus
    notes: tuple[Note, ...]

    @property
    def citation(self) -> str:
        return citation_of(self.identifier, self.title, self.num)

    def material(self) -> dict[str, Any]:
        """What a request and the layer built from its answer take from the
        Code, apart from what names the version (the release point, the
        content hash and the XML itself): the citation and heading, the text
        stream with its provisions, segments and footnotes, the source credit
        and its references, and the notes as a request holds them, in full
        with their references or by heading alone. Two versions of a section
        with the same material have the same request but for the line that
        names the release point, and the same layer but for `content_hash`
        and `release` (ADR-0141)."""
        section = self.section
        return {
            "identifier": self.identifier,
            "title": self.title,
            "num": self.num,
            "heading": self.heading,
            "text": section.text,
            "number": section.number,
            "blocks": [(b.key, b.identifier, b.start, b.end, b.parent) for b in section.blocks],
            "segments": [(s.key, s.role, s.block, s.extent, s.holes, s.view) for s in section.segments],
            "footnotes": [(note.key, note.text, note.ranges) for note in section.footnotes],
            "credit": self.apparatus.credit,
            "credit_refs": [(ref.href, ref.text) for ref in self.apparatus.credit_refs],
            "notes": [
                (note.key, note.topic, note.heading, note.paragraphs, note.cites)
                if note.full
                else (note.key, note.heading)
                for note in self.notes
                if note.paragraphs
            ],
        }


def read(citation_or_identifier: str, fetcher: Fetcher, *, release: str | None = None) -> Reading:
    """The section the Code site serves for a citation or an identifier, at
    its newest release point or at the one `release` names."""
    identifier = _resolve(citation_or_identifier, fetcher)
    url = quote(CODE_API, identifier)
    if release:
        url += "?release=" + urllib.parse.quote(release, safe="")
    answer = fetcher.get(url)
    if answer.status != 200 or not isinstance(answer.body, dict):
        raise CollectError(f"{identifier}: the Code site answered {answer.status}")
    section = answer.body
    xml = section["xml"]
    parser = parser_for_fragment(xml)
    root = etree.fromstring(xml)
    stream = parser.text_stream(root)
    apparatus = parser.apparatus(root)

    notes = tuple(
        Note(
            key=f"N{note.index + 1}",
            index=note.index,
            topic=note.topic,
            heading=note.heading,
            paragraphs=tuple(p.text for p in note.paragraphs),
            full=note.topic in NOTE_TOPICS,
            cites=tuple(tuple((ref.href, ref.text) for ref in p.refs) for p in note.paragraphs),
        )
        for note in apparatus.notes
    )
    served = section.get("served_from") or section.get("release") or {}
    return Reading(
        identifier=section["identifier"],
        title=str(section["title_num"]),
        num=section.get("num"),
        heading=section.get("heading"),
        release=served.get("label", ""),
        content_hash=section["content_hash"],
        status=section.get("status"),
        xml=xml,
        section=section_text(section["identifier"], stream),
        apparatus=apparatus,
        notes=notes,
    )


def collect(citation_or_identifier: str, fetcher: Fetcher) -> Packet:
    reading = read(citation_or_identifier, fetcher)
    warnings: list[str] = []
    # In a title enacted as positive law the Acts set a section out under the
    # number the Code has for it.
    enacted = _positive_law(reading.title, fetcher)
    sources = _sources(
        reading.apparatus,
        fetcher,
        warnings,
        number=_number(reading.num) if enacted else None,
        title=reading.title if enacted else None,
        heading=reading.heading if enacted else None,
    )
    return Packet(
        identifier=reading.identifier,
        citation=reading.citation,
        heading=squeeze(reading.heading or ""),
        release=reading.release,
        content_hash=reading.content_hash,
        status=reading.status,
        xml=reading.xml,
        section=reading.section,
        credit=reading.apparatus.credit,
        sources=sources,
        notes=reading.notes,
        warnings=tuple(warnings),
    )


def _resolve(text: str, fetcher: Fetcher) -> str:
    if text.startswith("/us/usc/"):
        return text
    answer = fetcher.get(CODE_API.rstrip("/") + "/citation?q=" + _query(text))
    body = answer.body if isinstance(answer.body, dict) else {}
    identifier = body.get("identifier") or body.get("section_identifier")
    if answer.status != 200 or not identifier or not body.get("exists", True):
        raise CollectError(f"{text!r} is not a section the Code site knows")
    return str(identifier)


def _query(text: str) -> str:
    from urllib.parse import quote as urlquote

    return urlquote(text, safe="")


# ----------------------------------------------------------------- sources


def _sources(
    apparatus: Apparatus,
    fetcher: Fetcher,
    warnings: list[str],
    *,
    number: str | None = None,
    title: str | None = None,
    heading: str | None = None,
) -> tuple[Source, ...]:
    """The closed list: each law the credit names, the Revised Statutes when it
    cites them, each further law an amendment note names or a Codification
    note names where it says what the text was based on, and the Code's
    editors.

    `number` is the section's number in the Code, given for a section of a
    title enacted as positive law: an Act that sets the section out prints it
    under that number, and the numbers the credit gives are the Act's own
    sections. `title` is that title's number, which the Act that enacted the
    title sets its sections out under, and `heading` is the section's heading
    in the Code. Where the credit says the section was enacted under another
    number and renumbered (`_Credit.enacted_as`), the section's own law is
    read at that number, and a later law at the Code's number and then at
    that one."""
    order: list[str] = []
    cited: dict[str, list[Reference]] = {}
    pages: dict[str, list[str]] = {}
    in_credit: set[str] = set()
    credit_refs = _with_laws_in_words(apparatus.credit, apparatus.credit_refs)
    credit = _read_credit(apparatus.credit, credit_refs)
    placed = credit.placed

    current: str | None = None
    for ref in credit_refs:
        law = law_of(ref.href)
        if law:
            current = law
            if law not in cited:
                order.append(law)
                cited[law] = []
            in_credit.add(law)
            cited[law].append(ref)
        elif current and _PAGE.match(ref.href):
            pages.setdefault(current, []).append(ref.href)

    for note in apparatus.notes:
        for paragraph in note.paragraphs:
            based_on = note.topic == "codification" and _BASED_ON.search(paragraph.text)
            if note.topic != "amendments" and not based_on:
                continue
            for ref in paragraph.refs:
                law = law_of(ref.href)
                if not law:
                    continue
                if law not in cited:
                    order.append(law)
                    cited[law] = []
                cited[law].append(ref)

    revised = _revised_statutes(apparatus.credit)
    resolutions = _resolutions(apparatus.credit)
    # The law the section's own text is in: the first the credit cites, or the
    # one the credit says added the section. A credit that begins with the
    # Revised Statutes or with a joint resolution cited by number names no
    # such law.
    first = credit.first
    if first and revised and 0 <= apparatus.credit.find(revised.label) < apparatus.credit.find(cited[first][0].text):
        first = None
    if first and resolutions and resolutions[0][0] < apparatus.credit.find(cited[first][0].text):
        first = None
    added_by = credit.added_by if first else None
    own_law = added_by or first
    own = (number,) if number else _own_numbers(credit, first) if first else ()
    enacted_as = credit.enacted_as if number else None

    sources: list[Source] = []
    for law in order:
        # The divisions and titles of the law that the Code names, in a
        # reference or in the credit's words: where it gives a section by
        # number alone, the section is looked for in these.
        sections = placed.get(law, {})
        named = [*(_above(ref.href, law) for ref in cited[law]), *sections.values()]
        parts = list(dict.fromkeys(part for part in named if part != law))
        # The sections the credit prints as words, where no reference names them.
        referenced = {_section_tail(ref.href, law) for ref in cited[law]}
        listed = [ref for ref in credit.listed.get(law, ()) if _section_tail(ref.href, law) not in referenced]
        # Every page the credit prints for the law, after any of its references.
        law_pages = tuple(dict.fromkeys(page for ref in cited[law] for page in credit.pages.get(ref.href, ())))
        texts: list[StatuteText] = []
        record: dict[str, Any] = {}
        for chosen in (_narrowest([*cited[law], *listed]), _narrowest(cited[law])):
            for ref in chosen:
                text, law_record = _statute_text(
                    credit.former.get(ref.href, ref),
                    law,
                    pages.get(law, []),
                    fetcher,
                    parts,
                    sections,
                    numbers=own if not enacted_as else (enacted_as,) if law == own_law else (*own, enacted_as),
                    whole=law == own_law,
                    positive=number is not None,
                    printed=_printed_for(ref, law, credit.pages),
                    title=title,
                    heading=heading,
                    law_pages=law_pages,
                )
                record = record or law_record
                if text.kind == "none" and any(ref is one for one in listed):
                    continue
                if any(t.served and t.served == text.served and t.text == text.text for t in texts):
                    continue
                # `§ 306(a)(2)` and `§ 306(a)` set out the same section: one long text for the two.
                if len(text.text) > STATUTE_CHARS and any(
                    len(t.text) > STATUTE_CHARS and (t.text in text.text or text.text in t.text) for t in texts
                ):
                    continue
                texts.append(text)
            if texts:
                break
        # A record in another volume of the Statutes at Large than the credit
        # prints for the law is another law's, and nothing is read from it.
        other = _another_law(law, record, pages.get(law, [])) if law in in_credit else None
        if other:
            texts = [StatuteText(href=law, served=None, label=law_label(law), kind="none", text="", why=other)]
            record = {}
        if added_by and law == first:
            why = f"the credit says {law_label(added_by)} added the section"
            texts = [StatuteText(href=texts[0].href, served=None, label=texts[0].label, kind="none", text="", why=why)]
        if all(t.kind == "none" for t in texts):
            warnings.append(f"{law}: no statute text ({'; '.join(t.why or '' for t in texts)})")
        # A public law the site does not hold is named from its Statute Compilation.
        record = record or (not other and _compilation(law, fetcher)) or {}
        titles = record.get("short_titles") or []
        # A law the site has no record of takes the date the credit prints for it.
        printed = _credit_date(apparatus.credit, cited[law]) if law in in_credit else None
        sources.append(
            Source(
                id=source_id(law),
                kind="law",
                label=law_label(law),
                href=law,
                enacted=record.get("enacted") or _act_date(law) or printed,
                title=titles[0] if titles else None,
                name=None if other else _act_name(record.get("compilation") or law, titles, fetcher),
                stat=record.get("citation"),
                in_credit=law in in_credit,
                cited=tuple(dict.fromkeys(ref.text for ref in cited[law])),
                texts=tuple(texts),
            )
        )
    if revised:
        # In the credit's order: before the first law the credit names after it.
        at = apparatus.credit.find(revised.label)
        later = [
            n
            for n, source in enumerate(sources)
            if source.in_credit and any(apparatus.credit.find(text) > at for text in source.cited)
        ]
        sources.insert(later[0] if later else len(sources), revised)
    for at, resolution in resolutions:
        # In the credit's order: before the first law the credit names after
        # it, and otherwise after the last law the credit names.
        named = [n for n, source in enumerate(sources) if source.in_credit]
        later = [n for n in named if any(apparatus.credit.find(text) > at for text in sources[n].cited)]
        sources.insert(later[0] if later else named[-1] + 1 if named else 0, resolution)
    sources.append(Source(id=EDITORS, kind="editors", label="Code editors"))
    return tuple(sources)


NAME_DEPTH = 4
"""How many levels below a law are read to reach its first section or its last."""

NAME_OPENS = 300
"""How many characters into a law's first section the sentence that names the
law can begin."""

_CLOSING = re.compile(r"[”\"]")
_OPENING = re.compile(r"[^“\"]{0,10}?[“\"‘]\s*|\s*(?:the\s+)?")
_ENDS = re.compile(r"[.,]?[”\"’']|\s*[.;:]|\s*$")
"""What follows a listed title in the sentence that declares it: its closing
quotation mark, or the end of the sentence where it has none."""
_QUOTED = re.compile(r"[^“\"]{0,10}?[“\"]\s*([^“”\"]{3,200}?)[.,]?\s*[“”\"]")
"""The name a declaring sentence gives between double quotation marks, with
at most ten characters before the opening mark (`the`, and `I he` in the
conversion of a scanned page). The closing mark is an opening one in some
files (`“Geothermal Steam Act Amendments of 1988“`)."""
_CLOSES = re.compile(r"[.,]?\s*[“”\"’']?\s*[.;:]?\s*$")
"""What stands between a name and the end of a section the name ends."""
_DECLARES = re.compile(
    r"(?:(?:^|[.;:—–()\]”\"’']\s*)[Tt]his|[A-Z]{2,}\s+This|\bThat,?\s+this)\s+"
    r"(?:A[a-z]t|(?:[Jj]oint\s+)?[Rr]esolution)"
    r"(?:,[^.;“”\"]{0,200},|\s+(?:with|divided|together)\b[^.;“”\"]{0,200}?)?"
    r"\s+(?:(?:shall|may)\s+)?(?:be|lie)\s+(?:known|cited)(?:\s+and\s+(?:may\s+be\s+)?(?:known|cited))?\s+as\b"
)
"""A sentence in which an Act names itself: `This Act may be cited as` at
the start of a sentence or a parenthesis, with `That this Act` and `This
joint resolution`, with `shall be known as`, `may be known as`, `shall be
known and may be cited as` and `That this Act be cited as`, and with words
about its table of contents after the subject (`This Act, with the following
table of contents, may be cited as`). `A[a-z]t` and `lie` take the conversion
of a scanned page that reads `Art` and `may lie cited`. A
title's or a division's own sentence (`This title may be cited as`) and one
about another Act (`the Act of August 29, 1935, as in force prior to the
enactment of this Act, may be cited as`) are not matched."""


def _short_title(listed: str) -> str:
    """A short title as the site lists it, without what follows its closing
    quotation mark (`Rehabilitation Act of 1973”:`, `FAST Act” or the`)."""
    return squeeze(_CLOSING.split(listed, maxsplit=1)[0].strip("“‘'’.,;: "))


def _end_section(law: str, fetcher: Fetcher, *, last: bool) -> str | None:
    """The first section of a law in the order of its text, or the last, read
    from the site's lists of each part's children. Nothing where a division
    stands at that end of the law, or no section is reached in `NAME_DEPTH`
    levels."""
    at = law
    for _ in range(NAME_DEPTH):
        children = [child for child in _answer(fetcher, at).get("children") or () if child.get("identifier")]
        if not children:
            return None
        child = children[-1 if last else 0]
        at = child["identifier"]
        if _division(at):
            return None
        if child.get("is_section"):
            return at
    return None


def _named(text: str, at: int, names: list[str]) -> tuple[str, int] | None:
    """The name a declaring sentence gives after `at`, and where the name
    ends: the listed title it gives, and otherwise the words it gives between
    double quotation marks."""
    rest = text[at:]
    opening = _OPENING.match(rest).end()
    for name in names:
        if rest.startswith(name, opening) and _ENDS.match(rest, opening + len(name)):
            return name, at + opening + len(name)
    if quoted := _QUOTED.match(rest):
        return squeeze(quoted.group(1)), at + quoted.end(1)
    return None


def _act_name(law: str, titles: list[str], fetcher: Fetcher) -> str | None:
    """The short title a law gives itself, or nothing.

    The site lists the short titles in a law in the order of its text: a
    title's and a division's among them, and another Act's that the law names.
    The first is the law's own in most laws and not in an omnibus law, whose
    first is a part's (`Child Pornography Prevention Act of 1996` for Pub. L.
    104–208), and the list of some laws lacks the law's own (Pub. L. 109–280
    lists the name of its title XIV alone).

    The name is read from a sentence `_DECLARES` matches in the law's first
    section, or in its last where the first gives none. In the first section
    the sentence begins within `NAME_OPENS` characters of the section's start
    or its name ends the section; in the last its name ends the section. A
    sentence elsewhere in a section names an Act the section sets out (Pub. L.
    98–473, section 101(c), sets out the Department of the Interior and
    Related Agencies Appropriations Act, 1985). A section inside a division is
    not read: `This Act` there is the Act the division sets out. A law the
    site lists no short title for is not read."""
    names = list(dict.fromkeys(name for name in map(_short_title, titles) if name))
    if not names:
        return None
    read: set[str] = set()
    for last in (False, True):
        section = _end_section(law, fetcher, last=last)
        if not section or section in read:
            continue
        read.add(section)
        text = squeeze(_answer(fetcher, section).get("text") or "")
        for sentence in _DECLARES.finditer(text):
            if found := _named(text, sentence.end(), names):
                name, end = found
                if (not last and sentence.start() <= NAME_OPENS) or _CLOSES.match(text, end):
                    return name
    return None


def act_name(law: str, fetcher: Fetcher) -> str | None:
    """The short title a law gives itself, by the law's identifier: read from
    the law, or from the site's Statute Compilation of a public law the site
    does not hold."""
    record = _answer(fetcher, law).get("law") or _compilation(law, fetcher) or {}
    return _act_name(record.get("compilation") or law, record.get("short_titles") or [], fetcher)


def _with_laws_in_words(credit: str, refs: tuple[Reference, ...]) -> tuple[Reference, ...]:
    """A credit's references, and one more for each public law the credit
    prints as words outside them. `(Pub. L. 89– 554, Sept. 6, 1966, 80 Stat.
    416.)` has a reference for the page alone: the law is `/us/pl/89/554`,
    the reference's text is the words as printed, and it stands among the
    others where the credit prints it."""
    placed: list[tuple[int, int, Reference]] = []
    at = 0
    for ref in refs:
        start = credit.find(ref.text, at)
        if start >= 0:
            at = start + len(ref.text)
        placed.append((start if start >= 0 else at, at, ref))
    added = [
        (match.start(), match.end(), Reference(f"/us/pl/{match.group(1)}/{match.group(2)}", match.group(0)))
        for match in _LAW_IN_WORDS.finditer(credit)
        if not any(start <= match.start() < end for start, end, _ in placed)
    ]
    if not added:
        return refs
    return tuple(ref for _, _, ref in sorted([*placed, *added], key=lambda item: item[:2]))


def _revised_statutes(credit: str) -> Source | None:
    """The Revised Statutes as a source, when the credit cites them."""
    found = list(dict.fromkeys(match.group(0) for match in _REVISED.finditer(credit)))
    if not found:
        return None
    return Source(
        id=REVISED_STATUTES,
        kind="law",
        label=found[0],
        enacted=REVISED_STATUTES_ENACTED,
        title="Revised Statutes",
        name="Revised Statutes",
        in_credit=True,
        cited=tuple(found),
        texts=(
            StatuteText(
                href="",
                served=None,
                label=found[0],
                kind="none",
                text="",
                why="the Statutes at Large site serves no text of the Revised Statutes",
            ),
        ),
    )


def _resolutions(credit: str) -> list[tuple[int, Source]]:
    """Each joint resolution the credit cites by its number, as a source, with
    where the credit first names it."""
    found: dict[str, tuple[int, date, str, list[str], str | None]] = {}
    for match in _RESOLUTION.finditer(credit):
        number = match.group("lead") or match.group("tail")
        month, day, year = (match.group("after") or match.group("before")).replace(",", "").split()
        enacted = date(int(year), _MONTHS.index(month) + 1, int(day))
        end = credit.find(";", match.end())
        entry = credit[match.start() : end if end >= 0 else len(credit)]
        page = _RESOLUTION_PAGE.search(entry, match.end() - match.start())
        said = (entry[: page.start()] if page else entry).rstrip(" ,.)")
        held = found.setdefault(
            f"res-{enacted.isoformat()}-no{number}", (match.start(), enacted, number, [], page.group(0) if page else None)
        )
        if said not in held[3]:
            held[3].append(said)
    sources = []
    for identifier, (at, enacted, number, cited, page) in found.items():
        label = f"Joint Res. of {_MONTHS[enacted.month - 1]} {enacted.day}, {enacted.year}, No. {number}"
        why = "the Statutes at Large site holds no text of the resolution"
        text = StatuteText(href="", served=None, label=cited[0], kind="none", text="", why=why)
        source = Source(
            id=identifier,
            kind="law",
            label=label,
            enacted=enacted.isoformat(),
            stat=page,
            in_credit=True,
            cited=tuple(cited),
            texts=(text,),
        )
        sources.append((at, source))
    return sources


def _act_date(law: str) -> str | None:
    parts = law.split("/")
    return parts[3] if parts[2] == "act" else None


def _another_law(law: str, record: dict[str, Any], pages: list[str]) -> str | None:
    """Why the site's record at a law's address is another law's: its citation
    is to a volume of the Statutes at Large that none of the pages the credit
    prints for the law is in. The site holds an Act of 72 Stat. 177 at
    `/us/pl/85/177`, and the credit of 22 U.S.C. 2021 cites Pub. L. 85–177 at
    71 Stat. 453."""
    held = _VOLUME.match(record.get("citation") or "")
    printed = list(dict.fromkeys(m.group(1, 2) for m in map(_PAGE.match, pages) if m))
    if not held or not printed or any(volume.lower() == held.group(1).lower() for volume, _ in printed):
        return None
    volume, page = printed[0]
    return (
        f"the Statutes at Large site holds the law of {record['citation']} as {law_label(law)}, "
        f"and the credit cites {volume} Stat. {page}"
    )


def _credit_date(credit: str, refs: list[Reference]) -> str | None:
    """The date the source credit prints for a law: `1986-10-17` from `Pub. L.
    99–499, title III, § 301, Oct. 17, 1986, 100 Stat. 1729`. It is looked for
    after the law's citation and before the next citation, or before the law
    the credit says added the section."""
    for ref in refs:
        at = credit.find(ref.text)
        if at < 0:
            continue
        start = at + len(ref.text)
        following = _CREDIT_NEXT.search(credit, start)
        printed = _CREDIT_DAY.search(credit, start, following.start() if following else len(credit))
        if printed:
            month, day, year = printed.group(0).replace(",", "").split()
            return date(int(year), _MONTHS.index(month) + 1, int(day)).isoformat()
    return None


def _narrowest(refs: list[Reference]) -> list[Reference]:
    """One reference per distinct target, and where any names a section, only
    those: `Pub. L. 102–166, title I` gives way to `Pub. L. 102–166, § 105(a)`.
    Where none names a section, the first: each would give the same pages."""
    distinct = list({ref.href: ref for ref in refs}.values())
    sections = [ref for ref in distinct if _SECTION.search(ref.href[len(law_of(ref.href) or "") :])]
    return sections or distinct[:1]


def _statute_text(
    ref: Reference,
    law: str,
    pages: list[str],
    fetcher: Fetcher,
    parts: list[str] | None = None,
    placed: dict[str, str] | None = None,
    *,
    numbers: tuple[str, ...] = (),
    whole: bool = False,
    positive: bool = False,
    printed: tuple[tuple[str, str], ...] = (),
    title: str | None = None,
    heading: str | None = None,
    law_pages: tuple[tuple[str, str], ...] = (),
) -> tuple[StatuteText, dict[str, Any]]:
    """The text of one cited provision. `parts` are the divisions and titles of
    the law that the Code names, and `placed` is the one the source credit puts
    each section in, by the section's number. `numbers` are the ones the credit
    gives the Code section in its own Act, or the section's number in the Code
    where `positive` says its title is enacted as positive law, and `whole`
    says the law is the one that enacted or added the section.

    A provision longer than `STATUTE_CHARS` that sets out a section numbered
    as one of `numbers` in quoted text is read as that section, with the
    provision's words before the quotation. For a title enacted as positive
    law, so is a section the provision sets out without quotation, under the
    title and chapters it enacts. That text, and a provision of the section's
    own law, is carried up to `SECTION_CHARS`.

    A provision of a public law the site does not hold is read from the
    site's Statute Compilation of the law, where it has one (`_compiled`).

    A provision of an Act that a section of the law enacts or sets out
    (`_set_out`) is read at its own address where the site holds it there,
    and otherwise from the pages the credit prints for it, `printed`
    (`_on_pages`).

    Where the credit cites the section's own law by a page alone, and `title`
    is the title of the Code the law enacted, the text is the section the law
    sets out under that title with the Code's `heading` or one of `numbers`,
    found on the cited page (`_enacted_on_pages`). Where the page lists no
    such section and the law has at most `ENACTING` sections and nothing
    else, it is the section one of them sets out (`_enacted_in_sections`).

    Where the credit cites a provision of the section's own law that enacts
    the title and does not print the section (`Pub. L. 103–272, § 1(e)`, the
    words "Title 49, United States Code, is amended by adding the following"),
    or that the site does not hold, the section is looked for on the pages
    the credit cites in the same way (ADR-0142). Where no cited page lists
    it, it is read from the words of a cited page that prints its mark
    (`_printed_on_pages`).

    A later law that restated the section is cited the same way (`renumbered
    § 31504 and amended Pub. L. 103–272, § 1(c), (e), July 5, 1994, 108 Stat.
    745, 1030`). Where the site does not hold the provision, the text is the
    section the law sets out on one of `law_pages`, the pages the credit
    prints for the law.

    Where the site holds no provision at the address the Code cites and
    answers with the section of the Act above it, and that section's words
    set the section out in quoted text, the section is read from those words
    (`_quoted_under`)."""
    address = _enacted_at(ref)
    answer = fetcher.get(quote(STATUTES_API, address))
    body = answer.body if isinstance(answer.body, dict) else {}
    record = body.get("law") or {}
    if answer.status != 200:
        compiled = None
        if answer.status == 404:
            compiled = _compiled(ref, law, fetcher, parts, placed, numbers=numbers, whole=whole, positive=positive)
        return compiled or (_none(ref, f"the Statutes at Large site answered {answer.status}"), record)

    # A law of 1901 to 1957 is listed under its law number, with the chapter
    # form the Code cites among its aliases.
    names = {law, record.get("identifier"), *(record.get("aliases") or [])}

    def enacted_there() -> StatuteText | None:
        """The section as the law that enacted its title sets it out, on a
        page the credit cites for the law."""
        if not (whole and positive and numbers and title):
            return None
        return _enacted_on_pages(ref, _expand(pages), names, numbers, title, heading, fetcher)

    def printed_there(kind: str) -> StatuteText | None:
        """The section as a cited page prints it, where the site holds it as
        no section of its own."""
        if not (whole and positive and numbers and title):
            return None
        return _printed_on_pages(ref, _expand(pages), names, numbers, kind, fetcher)

    def restated_there() -> StatuteText | None:
        """The section as a later law restated it, on a page the credit prints
        for the law."""
        if whole or not (positive and numbers and title and law_pages):
            return None
        on = [f"/us/stat/{volume}/{label.lower()}" for volume, label in law_pages]
        return _enacted_on_pages(ref, on, names, numbers, title, heading, fetcher)

    tail = address[len(law) :]
    section = _SECTION.search(tail)
    set_out = _set_out(ref, law)
    if set_out and not _served_there(body, set_out[1]):
        limit = SECTION_CHARS if whole else STATUTE_CHARS
        return _on_pages(ref, law, set_out, printed, fetcher, record, _text_kind(body), limit), record
    if section and not set_out and body.get("resolution") in ("prefix", "section_number"):
        # Not at the path the Code cites it by: a subtitle or a part stands
        # between the title and the section, or the Code gives the section's
        # number alone. The site finds a section by its number alone, whatever
        # stands above it, and serves the first. Each division of a law
        # numbers its own sections, so a section found that way has to be in
        # the division the Code names for it: the one in the reference, else
        # the one the credit lists the section under, else the one division
        # the Code names for the law. Otherwise it is looked for there.
        number, below = section.group(0), tail[section.end() :]
        own = _above(ref.href, law)
        listed = (placed or {}).get(number[2:].lower())
        named = [own] if own != law else [listed] if listed else [part for part in parts or [] if part != law]
        if body.get("resolution") == "prefix":
            again = _answer(fetcher, law + tail[section.start() :])
            if not again or again.get("resolution") == "prefix":
                set_out = _set_out_by(again or body, number[2:], fetcher)
                if set_out:
                    served, text = set_out
                    label = f"{ref.text}, as section {served.rsplit('/s', 1)[-1]} of the Act sets it out"
                    return _cut(ref.href, served, label, _text_kind(again or body), text, SECTION_CHARS), record
                enacted = enacted_there() or printed_there(_text_kind(again or body)) or restated_there()
                if enacted:
                    return enacted, record
                # The section of the Act the site served holds the provision
                # in its words and as no unit: the section is read there.
                held = again or body
                served = str(held.get("served_identifier") or "")
                if whole and numbers and held.get("level") == "section" and address.startswith(served + "/"):
                    under = _quoted_under(
                        squeeze(held.get("text") or ""), address[len(served) + 1 :].split("/"), numbers
                    )
                    if under:
                        label = f"{ref.text}, the section it sets out as section {under[0]}"
                        return _cut(ref.href, served, label, _text_kind(held), under[1], SECTION_CHARS), record
                return _none(ref, "not in this law as enacted"), record
            body = again
        divisions = list(dict.fromkeys(d for d in map(_division, named) if d))
        served = body.get("served_identifier") or ""
        if divisions and not (len(divisions) == 1 and served.startswith(divisions[0] + "/")):
            found = _sections_in(named, number, fetcher) or _sections_in(divisions, number, fetcher)
            if len(found) != 1:
                return _none(ref, _elsewhere(number[2:], served, len(found))), record
            body = _answer(fetcher, found[0] + below)
            if not body or body.get("resolution") == "prefix":
                return _none(ref, "not in this law as enacted"), record
    if section and int(body.get("occurrences") or 1) > 1:
        held = f"{body['occurrences']} sections under {body.get('served_identifier')}"
        return _none(ref, f"the Statutes at Large site holds {held}"), record

    kind = _text_kind(body)
    if body.get("level") == "section":
        provision = body.get("provision") or {}
        xml: str | None = None
        if provision.get("found") and provision.get("xml"):
            xml = provision["xml"]
            text = _provision_text(xml)
            served = provision.get("identifier") or body.get("served_identifier")
        else:
            text = squeeze(body.get("text") or "")
            served = body.get("served_identifier")
        if text:
            if numbers and len(text) > STATUTE_CHARS:
                set_out = _set_out_in(xml or _section_xml(fetcher, served), numbers, unquoted=positive)
                if set_out:
                    label = f"{ref.text}, the section it sets out as section {set_out[0]}"
                    return _cut(ref.href, served, label, kind, set_out[1], SECTION_CHARS), record
            # A provision that enacts the title and prints none of its
            # sections: the section is on the page the credit cites. A
            # provision that names the section amends it, and is the text.
            if not _prints_section(text, numbers) and not _names_section(text, numbers):
                enacted = enacted_there() or printed_there(kind)
                if enacted:
                    return enacted, record
            # A provision of the section's own law whose text, as the site
            # cuts it, ends before the section it sets out does: the section
            # is read from the text of the Act's whole section.
            if whole and numbers and xml and _left_open(text):
                beyond = _quoted_in_text(squeeze(body.get("text") or ""), text, numbers)
                if beyond:
                    label = f"{ref.text}, the section it sets out as section {beyond[0]}"
                    return _cut(ref.href, body.get("served_identifier"), label, kind, beyond[1], SECTION_CHARS), record
            return _cut(ref.href, served, ref.text, kind, text, SECTION_CHARS if whole else STATUTE_CHARS), record

    # A whole law, or a title of one: the pages the credit cites, as printed.
    if whole and positive and numbers and title:
        enacted = enacted_there()
        if enacted:
            return enacted, record
        within = _enacted_in_sections(body, numbers, fetcher)
        if within:
            served, number, text = within
            label = f"{ref.text}, the section it sets out as section {number}"
            return _cut(ref.href, served, label, kind, text, SECTION_CHARS), record
    collected: list[str] = []
    for page in _expand(pages):
        page_answer = fetcher.get(quote(STATUTES_API, page))
        documents = page_answer.body.get("documents", []) if isinstance(page_answer.body, dict) else []
        collected.extend(squeeze(d.get("text") or "") for d in documents if d.get("identifier") in names)
    text = " ".join(part for part in collected if part)
    if text:
        label = f"{ref.text} ({', '.join(_page_label(p) for p in _expand(pages))})"
        return _cut(ref.href, None, label, kind, text), record
    return _none(ref, "the credit names the law without a section, and no cited page holds its text"), record


def _enacted_on_pages(
    ref: Reference,
    pages: list[str],
    names: set[str | None],
    numbers: tuple[str, ...],
    title: str,
    heading: str | None,
    fetcher: Fetcher,
) -> StatuteText | None:
    """A section of a title of the Code as the law that enacted the title
    sets it out, where the credit cites the law by a page alone: `Pub. L.
    95–598, Nov. 6, 1978, 92 Stat. 2559` for 11 U.S.C. 303, and `June 25,
    1948, ch. 645, 62 Stat. 756` for 18 U.S.C. 1111.

    The Statutes at Large site holds each section such a law sets out as a
    section of its own, under the title (`/us/pl/95/598/tI/s101/t11/ch3/schI/s303`),
    and lists the units on a page with their numbers and headings. The text
    is one section on a cited page that stands under title `title`, read at
    its address: the section whole, on whatever pages it runs. The law's own
    section of the same number on the page (`/us/pl/95/598/tI/s101` beside
    11 U.S.C. 101) stands under no such title and is not taken.

    Pub. L. 103–272 sets out subtitles of title 49, and the site holds them
    beside the law's own sections with no level for the title
    (`/us/pl/103/272/stV/ptA/ch201/schI/s20101`). Where a page lists no
    section under the title, its sections that stand under a chapter and
    under no section of the law are taken in their place (ADR-0142).

    A law that adds a section to the title can end its provision at "the
    following:" on the site, with the section it adds as a section of its
    own beside the one that holds the provision: `/us/pl/103/305/tII/s41311`
    beside `/us/pl/103/305/tII/s205`, whose paragraph (a)(1) adds 49 U.S.C.
    41311. Where a page lists no section of the two kinds above, its sections
    that stand beside the cited provision's section under one of `numbers`
    are taken (`_beside_its_provision`), and one is read where its text
    begins with the section's mark in quotation (`“§41311.`).

    The section is the one on the page with the Code's `heading`, whatever
    number the text gives it: the scanned text of the Act of June 25, 1948,
    ch. 646, prints section 1917 of title 28 as `§ 1916`. Where no section or
    several have that heading, it is the one section with one of `numbers`.

    Nothing where no cited page lists such a section."""
    under = f"t{title}".lower()
    wanted = {number.lower() for number in numbers}
    sought = _letters(heading)
    for page in pages:
        answer = fetcher.get(quote(STATUTES_API, page))
        documents = answer.body.get("documents", []) if answer.status == 200 and isinstance(answer.body, dict) else []
        listed = [
            (unit, str(document.get("identifier") or ""))
            for document in documents
            if document.get("identifier") in names
            for unit in document.get("units") or []
            if unit.get("is_section")
        ]
        units = [unit for unit, _ in listed if under in str(unit.get("identifier") or "").lower().split("/")]
        if not units:
            units = [unit for unit, law in listed if _under_a_chapter(str(unit.get("identifier") or ""), law)]
        added = not units
        if added:
            units = [unit for unit, _ in listed if _beside_its_provision(unit, ref, wanted)]
        headed = [unit for unit in units if sought and _letters(unit.get("heading")) == sought]
        numbered = [unit for unit in units if str(unit.get("num") or "").lower() in wanted]
        if len(headed) == 1:
            found = headed[0]
        elif len(numbered) == 1:
            found = numbered[0]
        else:
            continue
        body = _answer(fetcher, found["identifier"])
        text = squeeze(body.get("text") or "")
        if body.get("level") != "section" or int(body.get("occurrences") or 1) > 1 or not text:
            continue
        number = str(found.get("num") or "")
        if added and not re.match(rf"{_QUOTED_MARK}{re.escape(number)}\.", text, re.IGNORECASE):
            # A section of the law's own beside the cited one, not one it adds.
            continue
        label = f"{ref.text}, the section it sets out as section {number}"
        if number.lower() not in wanted:
            label = f"{ref.text}, the section it sets out under this section's heading, numbered {number} in this text"
        return _cut(ref.href, body.get("served_identifier"), label, _text_kind(body), text, SECTION_CHARS)
    return None


_TITLE_MARK = r"(?<![“\"‘(])§ ?%s\.(?![0-9])"
_NEXT_TITLE_MARK = re.compile(r"(?<![“\"‘(])§ ?(\d+[A-Za-z]*(?:[–-]\d+[A-Za-z]*)*)\.|\b(?:SUB)?CHAPTER [0-9IVXLC]+[A-Z]?—")


def _printed_on_pages(
    ref: Reference,
    pages: list[str],
    names: set[str | None],
    numbers: tuple[str, ...],
    kind: str,
    fetcher: Fetcher,
) -> StatuteText | None:
    """A section of a title of the Code that the law enacting the title
    prints on a cited page and the Statutes at Large site holds as no section
    of its own. The site's answer for 108 Stat. 870 lists sections 20113 and
    20115 of title 49 as Pub. L. 103–272 sets them out, and the page's words
    print `§ 20114. Judicial procedures` between the two.

    The text is read from the page's words: from the section's mark, which
    the page prints once outside quotation, to the next section's mark or the
    next chapter's heading, on that page or on at most `PAGES_READ` pages
    after it. `numbers` are tried in order on each page. Nothing where no
    cited page prints a mark once, or no later mark ends the section."""
    for page in pages:
        match = _PAGE.match(page)
        if not match:
            continue
        volume, label = match.groups()
        document = _page_document(fetcher, volume, label, names)
        words = squeeze((document or {}).get("text") or "")
        for number in numbers:
            marks = list(re.finditer(_TITLE_MARK % re.escape(number), words))
            if len(marks) != 1:
                continue
            body, opening, following = words[marks[0].start() :], marks[0].end() - marks[0].start(), label
            for _ in range(PAGES_READ):
                ends = next(
                    (m for m in _NEXT_TITLE_MARK.finditer(body, opening) if (m.group(1) or "").lower() != number.lower()),
                    None,
                )
                if ends:
                    said = f"{ref.text}, the section it sets out as section {number} ({volume} Stat. {label})"
                    return _cut(ref.href, None, said, kind, body[: ends.start()].strip(), SECTION_CHARS)
                following = _page_beside(following, 1) or ""
                after = _page_document(fetcher, volume, following, names) if following else None
                if not after or len(body) > SECTION_CHARS:
                    break
                body = f"{body} {squeeze(after.get('text') or '')}"
    return None


def _letters(heading: str | None) -> str:
    """A heading's letters and digits, for comparing two prints of it."""
    return re.sub(r"[^a-z0-9]+", "", (heading or "").casefold())


_CHAPTER_LEVEL = re.compile(r"ch\d+[a-z]*", re.IGNORECASE)
_SECTION_LEVEL = re.compile(r"s\d.*", re.IGNORECASE)


def _under_a_chapter(identifier: str, law: str) -> bool:
    """Whether a section of `law` on the site stands under a chapter and under
    no section of the law: `/us/pl/103/272/stV/ptA/ch201/schI/s20101`, a
    section of title 49 as Pub. L. 103–272 sets it out, and not
    `/us/pl/103/272/s4`, a section of the law's own."""
    if not identifier.startswith(law + "/"):
        return False
    above = identifier[len(law) + 1 :].split("/")[:-1]
    return any(_CHAPTER_LEVEL.fullmatch(level) for level in above) and not any(
        _SECTION_LEVEL.fullmatch(level) for level in above
    )


_OWN_SECTION = re.compile(r"/s\d[^/]*")


def _beside_its_provision(unit: dict[str, Any], ref: Reference, wanted: set[str]) -> bool:
    """Whether a section on a page stands beside the section of the law that
    holds the provision `ref` cites, under one of the numbers `wanted`:
    `/us/pl/103/305/tII/s41311`, numbered 41311, beside `/us/pl/103/305/tII/s205`
    for the reference `Pub. L. 103–305, title II, § 205(a)(1)`. The section
    that holds the provision is not such a section."""
    holder = _OWN_SECTION.search(_enacted_at(ref), len("/us/"))
    if not holder:
        return False
    own = _enacted_at(ref)[: holder.end()]
    identifier = str(unit.get("identifier") or "")
    return (
        identifier != own
        and identifier.rsplit("/", 1)[0] == own.rsplit("/", 1)[0]
        and str(unit.get("num") or "").lower() in wanted
    )


_QUOTATION_ENDS = re.compile(r"”\.?(?=\s*(?:\(|SEC\.|$))")


def _quoted_under(section: str, below: list[str], numbers: tuple[str, ...]) -> tuple[str, str] | None:
    """A section set out in quoted text, read from the words of a section of
    an Act where the site holds no provision at the address the Code cites:
    `Pub. L. 103–429, § 6(51)(A)`, where the site's section 6 prints `(51) (A)
    Chapter 413 is amended by adding immediately after section 41311 the
    following: “§41312. …”. (B) …` and holds no (A) under (51).

    The text runs from the last print before the mark of the first designator
    in `below` (`(51)`), or from the mark, to the quotation mark that closes
    the section: the first one followed by a designator outside quotation, by
    `SEC.` or by the end of the text. The number and the text. `numbers` are
    tried in order, and a number the text marks twice gives nothing, as does
    a quotation nothing closes."""
    for number in numbers:
        marks = list(re.finditer(rf"{_QUOTED_MARK}{re.escape(number)}\.(?![0-9])", section, re.IGNORECASE))
        if not marks:
            continue
        if len(marks) > 1:
            return None
        closes = _QUOTATION_ENDS.search(section, marks[0].end())
        if not closes:
            return None
        start = marks[0].start()
        if below:
            opens = section.rfind(f"({below[0]})", 0, start)
            if opens >= 0:
                start = opens
        return number, squeeze(section[start : closes.end()])
    return None


def _prints_section(text: str, numbers: tuple[str, ...]) -> bool:
    """Whether a provision's words print a section under one of `numbers`:
    `§ 40122.` or `Sec. 40122.` in the text."""
    return any(
        re.search(rf"(?:§|\bsec(?:tion|\.))\s*{re.escape(number)}(?![0-9A-Za-z–-])", text, re.IGNORECASE)
        for number in numbers
    )


def _names_section(text: str, numbers: tuple[str, ...]) -> bool:
    """Whether a provision's words give one of `numbers` anywhere: `41107` in
    `In sections 41107, 41901(b)(1), 41902(a), and 41903(a) and (b), strike`,
    the words of Pub. L. 103–272, § 4(k)(1), which amends the sections that
    section 1(e) of the law sets out."""
    return any(re.search(rf"(?<![0-9A-Za-z]){re.escape(number)}(?![0-9A-Za-z–-])", text) for number in numbers)


def _left_open(text: str) -> bool:
    """Whether a provision's text opens a quotation and never closes one: the
    site's text of Pub. L. 111–207, § 3(a), ends inside the section 3507 it
    adds, where GPO's file ends the subsection."""
    return "“" in text and "”" not in text


_QUOTED_MARK = r"“\s*(?:§|sec(?:tion|\.))\s*"


def _quoted_in_text(section: str, provision: str, numbers: tuple[str, ...]) -> tuple[str, str] | None:
    """A section set out in quoted text, read from the words of the Act's
    whole section: the number, and the provision's words before its quotation
    followed by the text from “§ 3508. to the next quoted section's mark, or
    to the end of the Act's section. `numbers` are tried in order, and a
    number the text marks twice gives nothing."""
    lead = provision.split("“", 1)[0].strip()
    for number in numbers:
        marks = list(re.finditer(rf"{_QUOTED_MARK}{re.escape(number)}\.(?![0-9])", section, re.IGNORECASE))
        if not marks:
            continue
        if len(marks) > 1:
            return None
        start = marks[0].start()
        following = re.search(rf"{_QUOTED_MARK}\d", section[marks[0].end() :], re.IGNORECASE)
        end = marks[0].end() + following.start() if following else len(section)
        return number, squeeze(f"{lead} {section[start:end]}")
    return None


def _enacted_in_sections(body: dict[str, Any], numbers: tuple[str, ...], fetcher: Fetcher) -> tuple[str, str, str] | None:
    """A section of a title of the Code as one of the sections of the law
    that enacted the title sets it out: Pub. L. 98–89 has four sections, and
    its section 1 enacts subtitle II of title 46 as quoted text. `body` is
    the site's answer for the law, whose sections are read in order where it
    has at most `ENACTING` and nothing else. The identifier of the section of
    the law, the number as the law prints it, and the text."""
    children = body.get("children") or []
    if not 0 < len(children) <= ENACTING or not all(child.get("is_section") for child in children):
        return None
    for child in children:
        identifier = child.get("identifier") or ""
        set_out = _set_out_in(_section_xml(fetcher, identifier), numbers, unquoted=True)
        if set_out:
            return identifier, set_out[0], set_out[1]
    return None


def _compiled(
    ref: Reference,
    law: str,
    fetcher: Fetcher,
    parts: list[str] | None,
    placed: dict[str, str] | None,
    *,
    numbers: tuple[str, ...],
    whole: bool,
    positive: bool,
) -> tuple[StatuteText, dict[str, Any]] | None:
    """The text of a cited provision of a public law the Statutes at Large
    site does not hold, from the site's Statute Compilation of the law
    (`/us/sComp/99/499` for `/us/pl/99/499`): the provision with the later
    amendments of the Act carried out, in the Act's own words. Its kind is
    `compiled`, and its label says through which law the compilation runs.

    The compilation is read the way the law would be, with the same divisions,
    titles and numbers. Nothing where the site has no compilation that names
    the law as its own, or the compilation has no such provision. The record
    returned is `_compilation`'s."""
    record = _compilation(law, fetcher)
    if not record:
        return None
    home = record["compilation"]

    def there(href: str) -> str:
        return home + href[len(law) :] if href.startswith(law) else href

    text, _ = _statute_text(
        Reference(there(ref.href), ref.text),
        home,
        [],
        fetcher,
        [there(part) for part in parts or []],
        {number: there(part) for number, part in (placed or {}).items()},
        numbers=numbers,
        whole=whole,
        positive=positive,
    )
    if text.kind == "none":
        return None
    through = record["through"]
    amended = f"with amendments through Pub. L. {through.replace('-', '–')}" if through else "with later amendments"
    return StatuteText(ref.href, text.served, f"{text.label}, as compiled {amended}", "compiled", text.text, text.truncated), record


def _compilation(law: str, fetcher: Fetcher) -> dict[str, Any] | None:
    """The site's Statute Compilation of a public law it does not hold, as a
    record in the place of the law's: the law's identifier, the short titles
    the compilation lists, where the compilation is (`compilation`) and the
    law its amendments run through (`through`). Nothing for a law of another
    form, a law the site holds, or numbers under which the site has no
    compilation that names the law as its own."""
    numbered = _PUBLIC_LAW.match(law)
    if not numbered:
        return None
    home = f"/us/sComp/{numbered.group(1)}/{numbered.group(2)}"
    root = _answer(fetcher, home)
    its_law = root.get("law") or {}
    if its_law.get("identifier") != law or its_law.get("loaded"):
        return None
    return {
        "identifier": law,
        "short_titles": (root.get("compilation") or {}).get("short_titles") or [],
        "compilation": home,
        "through": ((root.get("currency") or {}).get("current_through") or {}).get("pl"),
    }


def _answer(fetcher: Fetcher, identifier: str) -> dict[str, Any]:
    """The site's answer for one identifier, or nothing where it has none."""
    answer = fetcher.get(quote(STATUTES_API, identifier))
    return answer.body if answer.status == 200 and isinstance(answer.body, dict) else {}


@dataclass(frozen=True)
class _Credit:
    """What a source credit says of its laws beyond its references."""

    placed: dict[str, dict[str, str]]
    """The division and title each section of a law is listed under, by the
    section's number."""

    listed: dict[str, tuple[Reference, ...]]
    """The sections of each law that the credit prints as words, as references."""

    former: dict[str, Reference]
    """For a reference the credit follows with `formerly § 412`, by its target:
    the section at the number the law enacted it under."""

    first: str | None
    """The first law the credit cites."""

    added_by: str | None
    """The law after `as added`, where those words follow the first law."""

    pages: dict[str, tuple[tuple[str, str], ...]]
    """The pages the credit prints for each of its references to a law, by
    the reference's target: the volume and the page as printed, `("114",
    "1654A–495")`."""

    enacted_as: str | None = None
    """The number the credit's first citation ends with, where the credit
    says the section was renumbered: `1746` in `62 Stat. 948, § 1746;
    renumbered § 1745`."""


def _read_credit(credit: str, refs: tuple[Reference, ...]) -> _Credit:
    """A source credit's words between its references. `Pub. L. 104–208, div.
    C, title III, §§ 305(a)(3), 306(a)(1)` has a reference for the law and its
    title and prints the sections as words; `§ 1196(a), (b)` prints the second
    subsection as words; `§ 413, formerly § 412` gives the number the section
    was enacted under; `§ 240, as added Pub. L. 104–208` says which law put
    the section in."""
    placed: dict[str, dict[str, str]] = {}
    listed: dict[str, list[Reference]] = {}
    former: dict[str, Reference] = {}
    first: str | None = None
    added_by: str | None = None
    found: list[tuple[Reference, int, int]] = []
    at = 0
    for ref in refs:
        start = credit.find(ref.text, at)
        if start >= 0:
            at = start + len(ref.text)
            found.append((ref, start, at))
    for n, (ref, _, end) in enumerate(found):
        law = law_of(ref.href)
        if not law:
            continue
        following = found[n + 1] if n + 1 < len(found) else None
        words = credit[end : following[1] if following else len(credit)]
        first = first or law
        if law == first and added_by is None and following and _AS_ADDED.search(words):
            adder = law_of(following[0].href)
            added_by = adder if adder and adder != law else None
        sections = placed.setdefault(law, {})
        path = _above(ref.href, law)
        own = _SECTION.search(ref.href[len(law) :])
        last: str | None = None
        if own:
            last = own.group(0)[2:]
            sections.setdefault(last.lower(), path)
        listing = at_reference = bool(own)
        for token in (token.strip() for token in re.sub(r"\[[^\]]*\]", "", words).split(",")):
            if _CREDIT_DATE.match(token):
                break
            was = _CREDIT_FORMER.fullmatch(token)
            if was:
                if at_reference:
                    said = f"{ref.text}, formerly § {was.group(1)}{was.group(2)}"
                    former[ref.href] = Reference(f"{path}/s{was.group(1)}{_below(was.group(2))}", said)
                at_reference = False
                continue
            division, title, cited = (
                pattern.fullmatch(token) for pattern in (_CREDIT_DIVISION, _CREDIT_TITLE, _CREDIT_SECTIONS)
            )
            if division:
                path, listing, at_reference = f"{law}/d{division.group(1)}", False, False
            elif title:
                path, listing, at_reference = f"{_division(path) or law}/t{title.group(1)}", False, False
            elif cited or listing:
                said = cited.group(1) if cited else token
                number = _CREDIT_NUMBER.match(said)
                listing = True
                if number:
                    last = number.group(0)
                    sections.setdefault(last.lower(), path)
                    rest = said[number.end() :]
                elif last and said.startswith("("):
                    rest = said
                else:
                    continue
                at_reference = False
                below = rest if _CREDIT_BELOW.fullmatch(rest) else ""
                words_for = f"{_path_words(path, law)}, § {last}{below}"
                listed.setdefault(law, []).append(Reference(f"{path}/s{last}{_below(below)}", words_for))
    pages: dict[str, tuple[tuple[str, str], ...]] = {}
    for n, (ref, _, _) in enumerate(found):
        if not law_of(ref.href):
            continue
        printed: list[tuple[str, str]] = []
        for m in range(n + 1, len(found)):
            later, _, later_end = found[m]
            if law_of(later.href):
                break
            volume = _STAT_PAGE.match(later.href)
            if not volume:
                continue
            # `114 Stat. 1654`, and the pages printed after it: `, 1654A–495.)`
            labels = [later.text.rsplit("Stat.", 1)[-1].strip()]
            after = credit[later_end : found[m + 1][1] if m + 1 < len(found) else len(credit)]
            for token in after.split(";")[0].split(",")[1:]:
                label = token.strip().rstrip(".)").strip()
                if not _PAGE_LABEL.fullmatch(label):
                    break
                labels.append(label)
            printed += [(volume.group(1), label) for label in labels if label]
        pages.setdefault(ref.href, tuple(printed))
    was = _CREDIT_ENACTED_AS.search(credit.split(";")[0]) if "renumbered §" in credit else None
    enacted_as = was.group(1) if was else None
    return _Credit(
        placed, {law: tuple(held) for law, held in listed.items()}, former, first, added_by, pages, enacted_as
    )


def _placed(credit: str, refs: tuple[Reference, ...]) -> dict[str, dict[str, str]]:
    """The division and title the source credit lists each section of a law
    under, by the section's number: `{"/us/pl/104/208": {"306":
    "/us/pl/104/208/dC/tIII"}}` from `Pub. L. 104–208, div. C, title III, §§
    305(a)(3), 306(a)(1)`."""
    return _read_credit(credit, refs).placed


def _enacted_at(ref: Reference) -> str:
    """The address of a provision as its Act numbers it. Where an Act misnumbers
    a provision the Code prints the number it should have in brackets after
    the Act's own, `Pub. L. 102–488, § 2(4)[(3)]`, and the reference's target
    ends with that number as a section, `/us/pl/102/488/s2/4/s3`. The Act
    holds the provision at `/us/pl/102/488/s2/4`."""
    supplied = _SUPPLIED.search(ref.text)
    if supplied and ref.href.endswith("/s" + supplied.group(1)):
        return ref.href[: -len(supplied.group(1)) - 2]
    return ref.href


def _set_out(ref: Reference, law: str) -> tuple[str, str] | None:
    """For a reference to a provision of an Act that a section of the law
    enacts or sets out, the section with what the reference names below it,
    and the provision's path in that Act: `/us/pl/106/398/s1` and
    `dC/tXXXVI/s3602` for `Pub. L. 106–398, § 1 [div. C, title XXXVI, §
    3602]`; `/us/pl/105/277/dA/s101/f` and `tVIII/s405/b` for `Pub. L.
    105–277, div. A, § 101(f) [title VIII, § 405(b)]`. None for any other
    reference."""
    if not _SET_OUT_WORDS.search(ref.text):
        return None
    parts = ref.href[len(law) :].strip("/").split("/")
    section = next((n for n, part in enumerate(parts) if _SECTION_PART.match(part)), None)
    if section is None:
        return None
    inner = next((n for n in range(section + 1, len(parts)) if _LEVEL_PART.match(parts[n])), None)
    if inner is None:
        return None
    return "/".join([law, *parts[:inner]]), "/".join(parts[inner:])


def _set_out_section(inner: str) -> tuple[str, str] | None:
    """The section a path inside a set-out Act names, and the path up to it:
    `3602` and `dC/tXXXVI/s3602` for `dC/tXXXVI/s3602/a`. None where the
    path names a title and no section."""
    parts = inner.split("/")
    at = next((n for n, part in enumerate(parts) if _SECTION_PART.match(part)), None)
    return None if at is None else (parts[at][1:], "/".join(parts[: at + 1]))


def _served_there(body: dict[str, Any], inner: str) -> bool:
    """Whether the site's answer for a set-out provision is that provision's
    own section, and not the section that sets its Act out or a section the
    site found by number."""
    named = _set_out_section(inner)
    served = str(body.get("served_identifier") or "")
    return bool(
        named
        and body.get("level") == "section"
        and body.get("resolution") in ("exact", "alias", "prefix")
        and served.lower().endswith("/" + named[1].lower())
    )


def _printed_for(
    ref: Reference, law: str, pages: dict[str, tuple[tuple[str, str], ...]]
) -> tuple[tuple[str, str], ...]:
    """The pages the credit prints for a reference. A note's reference to a
    set-out provision takes the pages of the credit's reference to the same
    section of the same Act, whatever each names below that section and
    above the section that sets the Act out (`Pub. L. 105–277, § 101(f)
    [title VIII, § 405(b)(1)]` in a note, `Pub. L. 105–277, div. A, § 101(f)
    [title VIII, § 405(b)]` in the credit)."""
    if ref.href in pages:
        return pages[ref.href]

    def place(href: str) -> tuple[str, tuple[str, str]] | None:
        set_out = _set_out(Reference(href, ref.text), law) if href.startswith(law + "/") else None
        named = _set_out_section(set_out[1]) if set_out else None
        return (_section_tail(set_out[0], law), named) if set_out and named else None

    mine = place(ref.href)
    return next((printed for href, printed in pages.items() if mine and place(href) == mine), ())


def _page_document(fetcher: Fetcher, volume: str, label: str, names: set[str | None]) -> dict[str, Any] | None:
    """What one page prints of the law, as the Statutes at Large site serves
    it: the page's text and the units that are on it. The site names a page
    as the volume prints it, in lower case: `/us/stat/114/1654a–495`."""
    answer = fetcher.get(quote(STATUTES_API, f"/us/stat/{volume}/{label.lower()}"))
    documents = answer.body.get("documents", []) if answer.status == 200 and isinstance(answer.body, dict) else []
    return next((d for d in documents if d.get("identifier") in names), None)


def _page_beside(label: str, step: int) -> str | None:
    """The label of the page `step` pages on: `2681–418` after `2681–417`."""
    number = _PAGE_NUMBER.search(label)
    if not number or int(number.group(0)) + step < 1:
        return None
    return label[: number.start()] + str(int(number.group(0)) + step)


def _on_pages(
    ref: Reference,
    law: str,
    set_out: tuple[str, str],
    printed: tuple[tuple[str, str], ...],
    fetcher: Fetcher,
    record: dict[str, Any],
    kind: str,
    limit: int = STATUTE_CHARS,
) -> StatuteText:
    """A provision of an Act that a section of the law enacts or sets out,
    read from the pages the credit prints for it. The site holds such an Act
    under addresses of its own (`/us/stat/114/1654A–1/dC/tXXXVI/s3602` for a
    bill a law enacts by reference) or under an address several Acts in the
    law share, and serves neither; it does serve each page with the units on
    it. The credit prints the page the law begins on and then the page of the
    provision, so the pages are tried from the last.

    The text is the provision's section, from where its number is printed
    (`Sec. 405.`) to where the next section begins, over the pages it runs
    on. Where the reference names no section, or no page shows a section of
    that number, it is the last page the credit prints, whole, and the label
    says so; that needs two printed pages, since one alone is the page the
    law begins on."""
    names = {law, record.get("identifier"), *(record.get("aliases") or [])}
    named = _set_out_section(set_out[1])
    for volume, label in reversed(printed) if named else ():
        document = _page_document(fetcher, volume, label, names)
        units = (document or {}).get("units") or []
        unit = next(
            (u for u in units if u.get("is_section") and str(u.get("num") or "").lower() == named[0].lower()),  # type: ignore[index]
            None,
        )
        if not document or not unit:
            continue
        text = _section_on_pages(document, unit, named[0], volume, label, fetcher, names, limit)  # type: ignore[index]
        if text:
            return _cut(ref.href, unit.get("identifier"), f"{ref.text} ({volume} Stat. {label})", kind, text, limit)
    if len(printed) > 1:
        volume, label = printed[-1]
        document = _page_document(fetcher, volume, label, names)
        text = squeeze((document or {}).get("text") or "")
        if text:
            said = f"{ref.text} ({volume} Stat. {label}, the page as printed)"
            return _cut(ref.href, None, said, kind, text, limit)
    if not printed:
        return _none(ref, "in an Act the law sets out, and no page is cited for it")
    return _none(ref, "in an Act the law sets out, and the pages the credit cites do not show it")


def _section_on_pages(
    document: dict[str, Any],
    unit: dict[str, Any],
    number: str,
    volume: str,
    label: str,
    fetcher: Fetcher,
    names: set[str | None],
    limit: int,
) -> str:
    """The text of the section numbered `number` that is on a page, from the
    page's text and its neighbours': from the section's number to the next
    section's. A section that runs on from the page before is read back to
    its number, at most `PAGES_BACK` pages, and otherwise from the top of the
    page. Empty where the page's text does not show where the section begins."""
    mark = re.compile(_SECTION_MARK % re.escape(number))
    identifier = unit.get("identifier")
    text = squeeze(document.get("text") or "")
    begins = mark.search(text)
    if begins:
        body = text[begins.start() :]
        opening = begins.end() - begins.start()
    elif document.get("unit_on_page") == identifier:
        # The section runs on from an earlier page.
        body, opening = text, 0
        before, earlier = "", label
        for _ in range(PAGES_BACK):
            earlier = _page_beside(earlier, -1) or ""
            previous = _page_document(fetcher, volume, earlier, names) if earlier else None
            if not previous:
                break
            words = squeeze(previous.get("text") or "")
            starts = list(mark.finditer(words))
            if starts:
                body = f"{words[starts[-1].start() :]} {before}{text}"
                opening = starts[-1].end() - starts[-1].start()
                break
            before = f"{words} {before}"
    else:
        return ""
    # To the next section's number, on this page or on the pages after it.
    following = label
    for _ in range(PAGES_READ):
        ends = next((m for m in _NEXT_SECTION.finditer(body, opening) if m.group(1).lower() != number.lower()), None)
        if ends:
            return body[: ends.start()].strip()
        if len(body) > limit:
            break
        following = _page_beside(following, 1) or ""
        after = _page_document(fetcher, volume, following, names) if following else None
        if not after or after.get("unit_on_page") != identifier:
            break
        body = f"{body} {squeeze(after.get('text') or '')}"
    return body.strip()


def _below(designators: str) -> str:
    """`(a)(1)` as the path below a section: `/a/1`."""
    return "".join(f"/{part}" for part in re.findall(r"\(([0-9A-Za-z]+)\)", designators))


def _path_words(path: str, law: str) -> str:
    """A law and what stands above a section in it, as a credit prints them:
    `Pub. L. 104–208, div. C, title III` for `/us/pl/104/208/dC/tIII`."""
    words = [law_label(law)]
    for part in path[len(law) :].split("/"):
        for prefix, word in _PART_WORDS:
            if part.startswith(prefix) and part[len(prefix) :]:
                words.append(f"{word} {part[len(prefix) :]}")
                break
    return ", ".join(words)


def _section_tail(href: str, law: str) -> str:
    """A reference's section and what it names below it, whatever stands
    above: `/s308/g/8/d` for `/us/pl/104/208/dC/tIII/s308/g/8/D`. Empty where
    the reference names no section."""
    tail = href[len(law) :]
    section = _SECTION.search(tail)
    return tail[section.start() :].lower() if section else ""


def _own_numbers(credit: _Credit, first: str) -> tuple[str, ...]:
    """The numbers the credit gives the Code section in the first law it
    cites, the number a section was enacted under before the one it has now."""
    was = [_section_tail(ref.href, first).split("/")[1][1:] for ref in credit.former.values() if law_of(ref.href) == first]
    return tuple(dict.fromkeys([*was, *credit.placed.get(first, {})]))


def _above(href: str, law: str) -> str:
    """What stands above the section in a reference: `/us/pl/104/208/dC/tIII`
    for `/us/pl/104/208/dC/tIII/s308/e/5`, and the reference itself where it
    names no section."""
    section = _SECTION.search(href[len(law) :])
    return href[: len(law) + section.start()] if section else href


def _division(part: str) -> str | None:
    """The division a part of a law is in: `/us/pl/104/208/dC` for
    `/us/pl/104/208/dC/tIII`. None for a part of a law without divisions."""
    law = law_of(part) or ""
    first = part[len(law) + 1 :].split("/")[0]
    return f"{law}/{first}" if first.startswith("d") else None


def _elsewhere(number: str, served: str, found: int) -> str:
    """Why a section the site found by number alone is not taken as the one cited."""
    if found > 1:
        return f"the division the Code names has {found} sections numbered {number}"
    return f"section {number} as the site finds it is {served}, and the division the Code names has no section {number}"


def _sections_in(parts: list[str], number: str, fetcher: Fetcher) -> list[str]:
    """The sections numbered `number` (`/s306`) in parts of a law, from the
    site's list of what each part holds."""
    found: list[str] = []
    waiting, seen = list(parts), set()
    while waiting and len(seen) < PARTS_READ:
        part = waiting.pop(0)
        if part in seen:
            continue
        seen.add(part)
        for child in _answer(fetcher, part).get("children") or []:
            identifier = child.get("identifier") or ""
            if not child.get("is_section"):
                waiting.append(identifier)
            elif "/" + identifier.rsplit("/", 1)[-1].lower() == number.lower() and identifier not in found:
                found.append(identifier)
    return found


def _none(ref: Reference, why: str) -> StatuteText:
    return StatuteText(href=ref.href, served=None, label=ref.text, kind="none", text="", why=why)


def _cut(
    href: str, served: str | None, label: str, kind: str, text: str, limit: int = STATUTE_CHARS
) -> StatuteText:
    return StatuteText(href, served, label, kind, text[:limit], len(text) > limit)


def _section_xml(fetcher: Fetcher, identifier: str | None) -> str | None:
    """A section of a law as the Statutes at Large site serves its XML."""
    if not identifier:
        return None
    answer = fetcher.text(quote(STATUTES_API, identifier) + "?format=xml")
    return answer.body if answer.status == 200 and isinstance(answer.body, str) else None


def _set_out_in(xml: str | None, numbers: tuple[str, ...], *, unquoted: bool = False) -> tuple[str, str] | None:
    """The section a provision sets out under one of `numbers`: its number as
    the Act prints it, and the provision's words before the text it sets out
    followed by the section's, with the heading the Act prints above the
    section's number. A section is set out in quoted text. With `unquoted`,
    one is also set out below the provision under the title, chapters and
    other levels the provision enacts (`_levels_above`). `numbers` are tried
    in order, and a number the provision sets out two sections under gives
    nothing. A section is found by the number its `<num>` prints
    (`_printed_number`) and otherwise by that element's `value`."""
    if not xml:
        return None
    try:
        root = etree.fromstring(xml.encode("utf-8"))
    except etree.XMLSyntaxError:
        return None
    quoted: dict[str, list[tuple[etree._Element, etree._Element, str]]] = {}
    printed: dict[str, list[tuple[etree._Element, etree._Element, str]]] = {}
    for section in root.iter(f"{{*}}{ACT.section}"):
        if section is root:
            continue
        within = next((a for a in section.iterancestors() if _local(a) == ACT.quoted_content), None)
        if within is None and unquoted:
            within = _levels_above(section, root)
        if within is None:
            continue
        number = _quoted_number(section)
        if number:
            quoted.setdefault(number.lower(), []).append((section, within, number))
        said = _printed_number(section)
        if said:
            printed.setdefault(_plain_dashes(said.lower()), []).append((section, within, said))
    for wanted in numbers:
        held = printed.get(_plain_dashes(wanted.lower())) or quoted.get(wanted.lower())
        if not held:
            continue
        if len(held) > 1:
            return None
        section, within, number = held[0]
        text = f"{_heading_above(section)} {_words(section)}"
        _drop_from(within, root)
        return number, squeeze(f"{_words(root)} {text}")
    return None


def _levels_above(section: etree._Element, root: etree._Element) -> etree._Element | None:
    """The outermost of the levels a section stands under below `root`, where
    it is set out without quotation: the `title` of
    `<section><chapeau/><title><chapter><section/></chapter></title></section>`,
    the form of Pub. L. 94–553, § 101, which sets out title 17. Nothing where
    the section is a child of `root`, or where anything other than a title,
    chapter or other such level stands between the two."""
    above: etree._Element | None = None
    for ancestor in section.iterancestors():
        if ancestor is root:
            return above
        if _local(ancestor) not in ACT.structure:
            return None
        above = ancestor
    return None


def _heading_above(section: etree._Element) -> str:
    """The heading an Act prints on the line above a quoted section's number,
    where its XML has the heading beside the section, in a wrapper that holds
    the two alone (`<level><heading/><section/></level>`). Nothing where the
    section has a heading of its own."""
    if section.find(f"{{*}}{ACT.heading}") is not None:
        return ""
    parent = section.getparent()
    beside = [child for child in parent if isinstance(child.tag, str)] if parent is not None else []
    if len(beside) == 2 and beside[1] is section and _local(beside[0]) == ACT.heading:
        return _words(beside[0])
    return ""


def _set_out_by(body: dict[str, Any], number: str, fetcher: Fetcher) -> tuple[str, str] | None:
    """A section a law does not have as its own, where one of the law's
    sections sets it out: the Act of Feb. 25, 1913, ch. 72, has one section,
    which amends the Act of 1910 to read as five quoted sections, and the Code
    cites the 1913 Act's § 2. `body` is the site's answer for the law: its
    sections are read where it has at most `SETTING_OUT` and nothing else.
    The section's identifier and the text, where one section sets it out."""
    children = body.get("children") or []
    if not 0 < len(children) <= SETTING_OUT or not all(child.get("is_section") for child in children):
        return None
    found: list[tuple[str, str]] = []
    for child in children:
        identifier = child.get("identifier") or ""
        set_out = _set_out_in(_section_xml(fetcher, identifier), (number,))
        if set_out:
            found.append((identifier, set_out[1]))
    return found[0] if len(found) == 1 else None


def _local(element: etree._Element) -> str:
    return etree.QName(element.tag).localname if isinstance(element.tag, str) else ""


def _quoted_number(section: etree._Element) -> str:
    """A quoted section's number: `240A` from `<num value="240A">“Sec. 240A. </num>`."""
    num = section.find(f"{{*}}{ACT.num}")
    if num is None:
        return ""
    value = (num.get("value") or "").strip().strip(".")
    if value:
        return value
    said = re.search(r"\d+[A-Za-z]*", "".join(num.itertext()))
    return said.group(0) if said else ""


_PRINTED_NUMBER = re.compile(r"(?:§|\bsec(?:tion|\.)?)\s*(\d+[A-Za-z]*(?:[–—-]\d+[A-Za-z]*)*)", re.IGNORECASE)


def _printed_number(section: etree._Element) -> str:
    """The number a quoted section's `<num>` prints after `§` or `Sec.`:
    `12302` from `<num value="121302">§ 12302. </num>`, where the value the
    site's XML gives is not the number on the page."""
    num = section.find(f"{{*}}{ACT.num}")
    if num is None:
        return ""
    said = _PRINTED_NUMBER.search("".join(num.itertext()))
    return said.group(1) if said else ""


def _plain_dashes(number: str) -> str:
    return number.replace("–", "-").replace("—", "-")


def _drop_from(element: etree._Element, root: etree._Element) -> None:
    """Take `element` and everything after it out of `root`."""
    node = element
    while node is not root:
        parent = node.getparent()
        if parent is None:
            return
        for later in list(node.itersiblings()):
            parent.remove(later)
        if node is element:
            parent.remove(node)
        else:
            node.tail = None
        node = parent


def _text_kind(body: dict[str, Any]) -> str:
    source = (body.get("law") or {}).get("source") or {}
    if source.get("collection") == "PLAW":
        return "gpo"
    match = re.fullmatch(r"STATUTE-(\d+)[A-Za-z]?", source.get("package") or "")
    if match and int(match.group(1)) >= FIRST_GPO_VOLUME:
        return "gpo"
    return "ocr"


def _provision_text(xml: str) -> str:
    """A provision's words, without the printed margin's notes or page marks."""
    return _words(etree.fromstring(xml))


def _words(root: etree._Element) -> str:
    for element in list(root.iter()):
        if isinstance(element.tag, str) and etree.QName(element.tag).localname in ("sidenote", "page"):
            parent = element.getparent()
            if parent is None:
                continue
            tail = element.tail or ""
            previous = element.getprevious()
            if previous is not None:
                previous.tail = (previous.tail or "") + tail
            else:
                parent.text = (parent.text or "") + tail
            parent.remove(element)
    return squeeze("".join(root.itertext()))


def _expand(pages: list[str]) -> list[str]:
    """`/us/stat/105/1074-1076` → its three pages; at most six pages a law."""
    out: list[str] = []
    for page in pages:
        match = _PAGE.match(page)
        if not match:
            continue
        volume, span = match.groups()
        if "-" in span and span.replace("-", "").isdigit():
            first, last = (int(n) for n in span.split("-"))
            out.extend(f"/us/stat/{volume}/{n}" for n in range(first, min(last, first + 5) + 1))
        else:
            out.append(page)
    return list(dict.fromkeys(out))[:6]


def _page_label(page: str) -> str:
    match = _PAGE.match(page)
    return f"{match.group(1)} Stat. {match.group(2)}" if match else page
