"""Step 1, collect: everything known about one section, with no model call.

A packet holds the section's text stream cut into segments, its source credit,
the notes that bear on where its words come from, the closed list of sources
the credit and the amendment notes name, and the text of each cited provision
as the Statutes at Large site serves it.

The section comes from the site's own API and the statute text from the
Statutes at Large site's. Both are read over HTTPS and cached on disk.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from lxml import etree

from ingest.parser import parser_for_fragment
from ingest.records import Apparatus, Reference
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

_LAW = re.compile(r"^/us/(?:pl/\d+/\d+|act/\d{4}-\d{2}-\d{2}/ch\d+[a-z]?)(?=/|$)", re.IGNORECASE)
_PAGE = re.compile(r"^/us/stat/(\d+[A-Za-z]?)/([A-Za-z]?\d+(?:-[A-Za-z]?\d+)?)$")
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
    `none` when there is no text to show."""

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
    number = squeeze(num or "").strip("§. ")
    appendix = _APPENDIX.match(identifier)
    if appendix:
        return f"{law_label('/us/' + appendix.group(2))}, § {number} ({appendix.group(1)} U.S.C. App.)"
    return f"{title} U.S.C. {number}"


def collect(citation_or_identifier: str, fetcher: Fetcher) -> Packet:
    identifier = _resolve(citation_or_identifier, fetcher)
    answer = fetcher.get(quote(CODE_API, identifier))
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
        )
        for note in apparatus.notes
    )
    warnings: list[str] = []
    sources = _sources(apparatus, fetcher, warnings)
    served = section.get("served_from") or section.get("release") or {}
    return Packet(
        identifier=section["identifier"],
        citation=citation_of(section["identifier"], section["title_num"], section.get("num")),
        heading=squeeze(section.get("heading") or ""),
        release=served.get("label", ""),
        content_hash=section["content_hash"],
        status=section.get("status"),
        xml=xml,
        section=section_text(section["identifier"], stream),
        credit=apparatus.credit,
        sources=sources,
        notes=notes,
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


def _sources(apparatus: Apparatus, fetcher: Fetcher, warnings: list[str]) -> tuple[Source, ...]:
    """The closed list: each law the credit names, the Revised Statutes when it
    cites them, each further law an amendment note names, and the Code's
    editors."""
    order: list[str] = []
    cited: dict[str, list[Reference]] = {}
    pages: dict[str, list[str]] = {}
    in_credit: set[str] = set()

    current: str | None = None
    for ref in apparatus.credit_refs:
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
        if note.topic != "amendments":
            continue
        for paragraph in note.paragraphs:
            for ref in paragraph.refs:
                law = law_of(ref.href)
                if not law:
                    continue
                if law not in cited:
                    order.append(law)
                    cited[law] = []
                cited[law].append(ref)

    sources: list[Source] = []
    for law in order:
        refs = _narrowest(cited[law])
        texts: list[StatuteText] = []
        record: dict[str, Any] = {}
        for ref in refs:
            text, law_record = _statute_text(ref, law, pages.get(law, []), fetcher)
            record = record or law_record
            if not any(t.served and t.served == text.served and t.text == text.text for t in texts):
                texts.append(text)
        if all(t.kind == "none" for t in texts):
            warnings.append(f"{law}: no statute text ({'; '.join(t.why or '' for t in texts)})")
        titles = record.get("short_titles") or []
        sources.append(
            Source(
                id=source_id(law),
                kind="law",
                label=law_label(law),
                href=law,
                enacted=record.get("enacted") or _act_date(law),
                title=titles[0] if titles else None,
                stat=record.get("citation"),
                in_credit=law in in_credit,
                cited=tuple(dict.fromkeys(ref.text for ref in cited[law])),
                texts=tuple(texts),
            )
        )
    revised = _revised_statutes(apparatus.credit)
    if revised:
        # In the credit's order: before the first law the credit names after it.
        at = apparatus.credit.find(revised.label)
        later = [
            n
            for n, source in enumerate(sources)
            if source.in_credit and any(apparatus.credit.find(text) > at for text in source.cited)
        ]
        sources.insert(later[0] if later else len(sources), revised)
    sources.append(Source(id=EDITORS, kind="editors", label="Code editors"))
    return tuple(sources)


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


def _act_date(law: str) -> str | None:
    parts = law.split("/")
    return parts[3] if parts[2] == "act" else None


def _narrowest(refs: list[Reference]) -> list[Reference]:
    """One reference per distinct target, and where any names a section, only
    those: `Pub. L. 102–166, title I` gives way to `Pub. L. 102–166, § 105(a)`."""
    distinct = list({ref.href: ref for ref in refs}.values())
    sections = [ref for ref in distinct if _SECTION.search(ref.href[len(law_of(ref.href) or "") :])]
    return sections or distinct


def _statute_text(
    ref: Reference, law: str, pages: list[str], fetcher: Fetcher
) -> tuple[StatuteText, dict[str, Any]]:
    answer = fetcher.get(quote(STATUTES_API, ref.href))
    body = answer.body if isinstance(answer.body, dict) else {}
    record = body.get("law") or {}
    if answer.status != 200:
        return _none(ref, f"the Statutes at Large site answered {answer.status}"), record

    if body.get("resolution") == "prefix":
        # Not at the path the Code cites it by. The site also finds a section
        # by its number alone, whatever titles and parts stand above it.
        tail = ref.href[len(law) :]
        section = _SECTION.search(tail)
        if section:
            retry = fetcher.get(quote(STATUTES_API, law + tail[section.start() :]))
            retried = retry.body if isinstance(retry.body, dict) else {}
            if retry.status == 200 and retried.get("resolution") != "prefix":
                body = retried
        if body.get("resolution") == "prefix":
            if _SECTION.search(tail):
                return _none(ref, "not in this law as enacted"), record

    kind = _text_kind(body)
    if body.get("level") == "section":
        provision = body.get("provision") or {}
        if provision.get("found") and provision.get("xml"):
            text = _provision_text(provision["xml"])
            served = provision.get("identifier") or body.get("served_identifier")
        else:
            text = squeeze(body.get("text") or "")
            served = body.get("served_identifier")
        if text:
            return _cut(ref.href, served, ref.text, kind, text), record

    # A whole law, or a title of one: the pages the credit cites, as printed.
    # A law of 1901 to 1957 is listed under its law number, with the chapter
    # form the Code cites among its aliases.
    names = {law, record.get("identifier"), *(record.get("aliases") or [])}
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


def _none(ref: Reference, why: str) -> StatuteText:
    return StatuteText(href=ref.href, served=None, label=ref.text, kind="none", text="", why=why)


def _cut(href: str, served: str | None, label: str, kind: str, text: str) -> StatuteText:
    truncated = len(text) > STATUTE_CHARS
    return StatuteText(href, served, label, kind, text[:STATUTE_CHARS], truncated)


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
    root = etree.fromstring(xml)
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
