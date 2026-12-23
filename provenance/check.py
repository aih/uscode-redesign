"""Step 3, check and build: a model's answer becomes a layer, or a list of faults.

No model is involved. Every source the answer names has to be on the packet's
closed list, every quotation has to pick out one place in its segment, every
pointer has to resolve, and no two marks may claim the same character. What
passes is laid over the text stream and written out as spans that tile it.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace
from typing import Any

from ingest.records import utf16_length
from provenance import layer as layer_format
from provenance.collect import EDITORS, Packet
from provenance.packet import Offsets, QuoteError, Segment, subtract

PIPELINE = "layers-1"


@dataclass(frozen=True)
class Claim:
    """What one character of the stream is attributed to."""

    source: str | None
    kind: str
    basis: str
    ref: str = ""
    orig: str = ""


@dataclass
class Built:
    layer: dict[str, Any] | None
    faults: list[str] = field(default_factory=list)
    entries: list[dict[str, Any]] = field(default_factory=list)
    """The answer's bases, marks and errors with ids (`B1`, `M1`, `E1`) and the
    stream ranges they resolved to, for the review and for the report."""


def build(packet: Packet, answer: dict[str, Any], *, built: dict[str, str] | None = None) -> Built:
    section = packet.section
    text = section.text
    faults: list[str] = []
    entries: list[dict[str, Any]] = []
    laws = {s.id for s in packet.sources if s.kind == "law"}
    # For one part of a section asked in parts (ADR-0132), the answer names
    # the part's segments and provisions alone. What is built from it shows
    # that the answer holds up; the section's layer is built from the parts'
    # answers joined.
    part = packet.part

    def pointer(value: str, where: str, basis: str) -> str:
        value = (value or "").strip()
        if basis in ("note", "footnote") and not value:
            faults.append(f"{where}: rests on a {basis} and names none")
            return ""
        if not value:
            return ""
        if value.startswith("F"):
            if not any(note.key == value for note in section.footnotes):
                faults.append(f"{where}: {value} is not a footnote of this section")
                return ""
        elif packet.note_paragraph(value) is None:
            faults.append(f"{where}: {value} is not a note paragraph of this section")
            return ""
        return value

    def source_of(value: str, kind: str, where: str) -> str | None:
        value = (value or "").strip()
        if kind == "open":
            return None
        if kind == "editorial":
            if value != EDITORS:
                faults.append(f"{where}: an editorial change has source {value!r}, not {EDITORS!r}")
            return EDITORS
        if value == EDITORS and kind == "editorial-under-law":
            return EDITORS
        if value not in laws:
            faults.append(f"{where}: {value!r} is not on the list of sources")
            return None
        return value

    # ------------------------------------------------------------------ bases
    by_block: dict[str, Claim] = {}
    by_heading: dict[str, Claim] = {}
    all_headings: Claim | None = None
    for number, base in enumerate(answer.get("bases", []), 1):
        where = f"B{number}"
        at = (base.get("at") or "").strip()
        basis = base.get("basis", "")
        raw = (base.get("source") or "").strip()
        kind = "editorial" if raw == EDITORS else "enacted"
        source = source_of(raw, kind, where)
        claim = Claim(source, kind, basis, pointer(base.get("note", ""), where, basis))
        entry = {"id": where, "type": "base", "at": at, "source": source, "basis": basis, "ref": claim.ref}
        entries.append(entry)
        if at == "H*":
            all_headings = claim
        elif re.fullmatch(r"H\d+", at):
            segment = section.segment(at)
            if segment is None:
                faults.append(f"{where}: {at} is not a heading of this section")
            elif part is not None and at not in part.segments:
                faults.append(f"{where}: {at} is a heading of another part")
            else:
                by_heading[at] = claim
        else:
            block = section.block_named(at)
            if block is None:
                faults.append(f"{where}: {at!r} is not a provision of this section")
            elif part is not None and block.key not in part.provisions:
                faults.append(f"{where}: {at!r} is a provision of another part")
            elif kind == "editorial":
                faults.append(f"{where}: a provision cannot have the editors as its base")
            else:
                by_block[block.key] = claim
    if packet.identifier not in by_block:
        faults.append("no base is given for the section (`.`)")

    # A base is `enacted` when it is the Act that enacted the section, and
    # `amendment` otherwise: a provision a later Act added or restated, or the
    # whole section where a note says a later Act restated it.
    enacting = by_block.get(packet.identifier)

    def settle(claim: Claim) -> Claim:
        if claim.kind != "enacted" or enacting is None:
            return claim
        first = claim.source == enacting.source and enacting.basis != "note"
        return claim if first else replace(claim, kind="amendment")

    by_block = {key: settle(claim) for key, claim in by_block.items()}
    by_heading = {key: settle(claim) for key, claim in by_heading.items()}
    all_headings = settle(all_headings) if all_headings is not None else None

    parents = {block.key: block.parent for block in section.blocks}

    def base_of(block: str | None) -> Claim | None:
        while block is not None:
            if block in by_block:
                return by_block[block]
            block = parents.get(block)
        return None

    # --------------------------------------------------------------- lay down
    claims: list[Claim | None] = [None] * len(text)
    marked = [False] * len(text)

    def lay(pieces: list[tuple[int, int]], claim: Claim) -> None:
        for start, end in pieces:
            for index in range(start, end):
                claims[index] = claim

    for segment in section.segments:
        own = subtract(segment.extent, segment.holes)
        if segment.role == "heading":
            claim = by_heading.get(segment.key) or all_headings or base_of(segment.block)
        else:
            claim = base_of(segment.block)
        if claim is not None:
            lay(own, claim)

    if section.number:
        lay([section.number], Claim(EDITORS, "editorial", "form"))
    for note in section.footnotes:
        lay(list(note.ranges), Claim(EDITORS, "editorial", "footnote", note.key))

    # ------------------------------------------------------------------ marks
    def place(item: dict[str, Any], where: str) -> tuple[Segment, list[tuple[int, int]]] | None:
        segment = section.segment((item.get("seg") or "").strip())
        if segment is None:
            faults.append(f"{where}: {item.get('seg')!r} is not a segment of this section")
            return None
        if part is not None and segment.key not in part.segments:
            faults.append(f"{where}: {segment.key} is a segment of another part")
            return None
        try:
            span = segment.locate(item.get("quote", ""), item.get("within") or None)
        except QuoteError as error:
            faults.append(f"{where} ({segment.key}): {error}")
            return None
        return segment, subtract(span, segment.holes)

    for number, mark in enumerate(answer.get("marks", []), 1):
        where = f"M{number}"
        kind = mark.get("kind", "")
        basis = mark.get("basis", "")
        source = source_of(mark.get("source", ""), kind, where)
        claim = Claim(source, kind, basis, pointer(mark.get("note", ""), where, basis), (mark.get("orig") or "").strip())
        entry = {
            "id": where, "type": "mark", "seg": mark.get("seg"), "quote": mark.get("quote"),
            "within": (mark.get("within") or "").strip(),
            "source": source, "kind": kind, "basis": basis, "ref": claim.ref, "orig": claim.orig,
            "why": (mark.get("why") or "").strip(),
        }  # fmt: skip
        entries.append(entry)
        placed = place(mark, where)
        if placed is None:
            continue
        _segment, pieces = placed
        entry["ranges"] = pieces
        if any(marked[i] for start, end in pieces for i in range(start, end)):
            faults.append(f"{where}: overlaps another mark")
            continue
        lay(pieces, claim)
        for start, end in pieces:
            for index in range(start, end):
                marked[index] = True

    # ----------------------------------------------------------- noted errors
    noted: list[str] = [""] * len(text)
    for number, error in enumerate(answer.get("errors", []), 1):
        where = f"E{number}"
        ref = pointer(error.get("ref", ""), where, "note")
        entry = {
            "id": where, "type": "error", "seg": error.get("seg"), "quote": error.get("quote"),
            "within": (error.get("within") or "").strip(), "ref": ref,
        }  # fmt: skip
        entries.append(entry)
        placed = place(error, where)
        if placed is None or not ref:
            continue
        entry["ranges"] = placed[1]
        for start, end in placed[1]:
            for index in range(start, end):
                noted[index] = ref

    # ------------------------------------------- whitespace between provisions
    for index, claim in enumerate(claims):
        if claim is not None:
            continue
        if not text[index].isspace():
            faults.append(f"character {index} ({text[index]!r}) belongs to no segment")
            continue
        owner = packet.identifier
        for block in section.blocks:
            if block.start <= index < block.end:
                owner = block.key
        found = base_of(owner)
        if found is not None:
            claims[index] = found

    if faults or any(claim is None for claim in claims):
        return Built(None, faults or ["some of the text has no source"], entries)

    # ------------------------------------------------------------------ spans
    spans: list[dict[str, Any]] = []
    used_refs: set[str] = set()
    start = 0
    for index in range(1, len(text) + 1):
        if index < len(text) and claims[index] == claims[start] and noted[index] == noted[start]:
            continue
        claim = claims[start]
        assert claim is not None
        span: dict[str, Any] = {"t": text[start:index], "s": claim.source, "k": claim.kind, "b": claim.basis}
        if claim.ref:
            span["ref"] = claim.ref
            used_refs.add(claim.ref)
        if claim.orig:
            span["orig"] = claim.orig
        if noted[start]:
            span["sic"] = noted[start]
            used_refs.add(noted[start])
        spans.append(span)
        start = index

    offsets = Offsets(text)
    refs: dict[str, dict[str, Any]] = {}
    for key in sorted(used_refs, key=_ref_order):
        if key.startswith("F"):
            note = next(n for n in section.footnotes if n.key == key)
            refs[key] = {"kind": "footnote", "text": note.text}
        else:
            match = re.fullmatch(r"N(\d+)\.(\d+)", key)
            assert match
            number, paragraph = int(match.group(1)), int(match.group(2))
            source_note = next(n for n in packet.notes if n.key == f"N{number}")
            body = source_note.paragraphs[paragraph - 1]
            refs[key] = {
                "kind": "note",
                "note": number,
                "p": paragraph,
                "topic": source_note.topic,
                "heading": source_note.heading,
                "text": body,
                "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            }

    sources = []
    for source in packet.sources:
        entry = {"id": source.id, "kind": source.kind, "label": source.label}
        if source.kind == "law":
            kinds = {t.kind for t in source.texts}
            entry["text"] = "gpo" if "gpo" in kinds else "ocr" if "ocr" in kinds else "none"
            if source.href:
                entry["href"] = source.href
            entry["in_credit"] = source.in_credit
            entry["cited"] = list(source.cited)
            for key, value in (("enacted", source.enacted), ("title", source.name), ("stat", source.stat)):
                if value:
                    entry[key] = value
        sources.append(entry)

    document = {
        "format": layer_format.FORMAT,
        "layer": layer_format.LAYER,
        "identifier": packet.identifier,
        "citation": packet.citation,
        "content_hash": packet.content_hash,
        "release": packet.release,
        "text_length": utf16_length(text),
        "text_sha256": layer_format.text_digest(text),
        "sources": sources,
        "refs": refs,
        "blocks": [
            {
                "id": block.identifier,
                "o": offsets.to_utf16(block.start),
                "n": offsets.to_utf16(block.end) - offsets.to_utf16(block.start),
            }
            for block in section.blocks
        ],
        "spans": spans,
        "built": {"pipeline": PIPELINE, **(built or {})},
    }
    problems = layer_format.validate(document, text)
    if problems:
        return Built(None, [f"layer: {problem}" for problem in problems], entries)
    return Built(document, [], entries)


def _ref_order(key: str) -> tuple[int, int, int]:
    numbers = [int(n) for n in re.findall(r"\d+", key)]
    return (0 if key.startswith("N") else 1, numbers[0], numbers[1] if len(numbers) > 1 else 0)


def statute_match(packet: Packet, layer: dict[str, Any], *, size: int = 5) -> dict[str, float]:
    """For each law with statute text, the share of the words attributed to it
    that stand in that text in the same run of `size` words. A figure for the
    set's report: low where the text is a poor conversion or the attribution is
    wrong, and it says which only alongside the review."""
    shares: dict[str, float] = {}
    for source in packet.sources:
        if source.kind != "law":
            continue
        statute = _words(" ".join(t.text for t in source.texts))
        if len(statute) < size:
            continue
        grams = {tuple(statute[i : i + size]) for i in range(len(statute) - size + 1)}
        total = hit = 0
        for span in layer["spans"]:
            if span.get("s") != source.id or span.get("k") not in ("enacted", "amendment"):
                continue
            words = _words(span["t"])
            covered = [False] * len(words)
            for i in range(len(words) - size + 1):
                if tuple(words[i : i + size]) in grams:
                    covered[i : i + size] = [True] * size
            total += len(words)
            hit += sum(covered)
        if total:
            shares[source.id] = round(hit / total, 4)
    return shares


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())
