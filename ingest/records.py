"""Normalized, schema-agnostic records emitted by every `UslmParser`.

Nothing downstream of `ingest/` may know whether a record came from USLM 1.x or
2.x — `schema_version` rides along as metadata so the original XML can always be
returned verbatim (CLAUDE.md architecture rule 2).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from verify_law_doc import PREFIX as FINGERPRINT_PREFIX
from verify_law_doc import fingerprint_xml

# Observed @status values. Not exhaustive and deliberately not an enum: Title 49
# in the USLM 2.x samples carries `renumbered`, which Title 16 never does, and
# early release points are expected to drift (CLAUDE.md gotcha 8).
STATUS_REPEALED = "repealed"
STATUS_OMITTED = "omitted"
STATUS_TRANSFERRED = "transferred"
STATUS_RESERVED = "reserved"
STATUS_RENUMBERED = "renumbered"


@dataclass(frozen=True, slots=True)
class GuidRef:
    """One `@id` guid found anywhere inside a section, with the provision it pins.

    `identifier` is the element's own `@identifier` when it has one, otherwise the
    nearest enclosing identifier (at minimum the section's). Elements such as `<p>`
    carry an `@id` but no `@identifier`, and `GET /us/usc/?id=` still has to resolve
    them to something retrievable — the containing provision is that something.

    A guid pins (provision, release point) and is never a cross-release identity
    (ADR-0003).
    """

    guid: str
    identifier: str


@dataclass(frozen=True, slots=True)
class NoteRecord:
    """A `<note>` attached to a section (directly or via a `<notes>` container)."""

    topic: str | None
    role: str | None
    heading: str | None
    xml: str


@dataclass(frozen=True, slots=True)
class NoteText:
    """One note as plain text (ADR-0069). `text` excludes the note's own heading,
    which rides in `heading`; the verbatim XML stays available on the section."""

    topic: str | None
    role: str | None
    heading: str | None
    text: str


def utf16_length(text: str) -> int:
    """The number of UTF-16 code units in `text` — what JavaScript calls its
    `length`. A character outside the Basic Multilingual Plane counts two."""
    return len(text.encode("utf-16-le")) // 2


@dataclass(frozen=True, slots=True)
class TextBlock:
    """One element of a section that carries an `@identifier`, as a range of the
    section's text stream. Offsets count UTF-16 code units, the unit a browser's
    `Range` uses; `end` is exclusive."""

    identifier: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class TextPart:
    """A part of the text stream that is not a provision's running text.

    `kind` is `num` or `heading` for a provision's designator or heading, with
    the provision's `@identifier` in `ref`; `footnote-ref` or `footnote` for a
    footnote's reference mark or its body, with the footnote's id in `ref`.
    Same offsets as `TextBlock`.
    """

    kind: str
    ref: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class TextStream:
    """A section's text nodes in document order, with nothing normalized
    (ADR-0101): every text node outside the source credit and the notes, exactly
    as the source writes it. The reader's HTML carries the same characters in the
    same order, which is what lets a layer address the page by offset."""

    text: str
    blocks: tuple[TextBlock, ...]
    parts: tuple[TextPart, ...]


@dataclass(frozen=True, slots=True)
class Reference:
    """A cross-reference with a machine-readable target, e.g. the `Pub. L.
    92–318, title IX, § 901` of a source credit and `/us/pl/92/318/tIX/s901`."""

    href: str
    text: str


@dataclass(frozen=True, slots=True)
class ApparatusParagraph:
    """One paragraph of a note, as plain text with the references it carries."""

    text: str
    refs: tuple[Reference, ...]


@dataclass(frozen=True, slots=True)
class ApparatusNote:
    """One note of a section, paragraph by paragraph. `index` is its position
    among the section's notes, the order `notes_text()` reports them in."""

    index: int
    topic: str | None
    role: str | None
    heading: str | None
    paragraphs: tuple[ApparatusParagraph, ...]


@dataclass(frozen=True, slots=True)
class Apparatus:
    """What the Code says about a section's text: the source credit and the notes."""

    credit: str
    credit_refs: tuple[Reference, ...]
    notes: tuple[ApparatusNote, ...]


def squash(value: str | None) -> str:
    """`value` with all whitespace removed, `None` as the empty string.

    The one normalizer every ADR-0074 comparison runs through — the reading
    text, the notes, the source credit, the heading. Element-boundary
    whitespace from the 2013–2015 converter is not a change (gotcha 8).
    """
    return "".join((value or "").split())


def text_hash_of(plain_text: str) -> bytes:
    """sha256 of `plain_text` with all whitespace removed (ADR-0074).

    Whitespace-insensitive because element-boundary whitespace from the
    2013–2015 converter otherwise reads as a text change; the recorded cost is
    that a genuine whitespace-only statutory change classifies as
    structure-only, which is also how the reader's redline treats it
    (ADR-0026).

    The digest carries no normalization version: `plain_text()` deciding to
    render something differently (Day 7's table handling is the live example)
    silently redefines what a stored hash means, and the repair is
    `version-changes --recompute`, which rebuilds every hash from the stored
    fragments. Named in ADR-0074's costs.
    """
    return hashlib.sha256(squash(plain_text).encode("utf-8")).digest()


FINGERPRINT_PROFILE = "usc-text-v1"
"""The `verify-law-doc` profile every stored fingerprint is computed under
(ADR-0127). A new profile is a new column, never a recomputation of this one."""


def text_fingerprint_of(fragment: object) -> bytes:
    """The 32-byte digest of a section's `usc-text-v1` fingerprint (ADR-0127).

    `fragment` is the section element (lxml) or its serialized XML.
    """
    value = fingerprint_xml(fragment, FINGERPRINT_PROFILE)
    return bytes.fromhex(value.removeprefix(FINGERPRINT_PREFIX))


def notes_hash_of(notes: tuple[NoteText, ...]) -> bytes:
    """sha256 of a stable serialization of `notes_text()` (ADR-0074).

    Each note's topic/role/heading/text, whitespace removed, joined with
    field and record separators so a value cannot bleed into its neighbour.
    """
    payload = "\x1e".join(
        "\x1f".join((squash(n.topic), squash(n.role), squash(n.heading), squash(n.text)))
        for n in notes
    )
    return hashlib.sha256(payload.encode("utf-8")).digest()


@dataclass(frozen=True, slots=True)
class SectionRecord:
    """One US Code section — the storage atom (ADR-0001).

    `xml` is the section element serialized verbatim, so sub-section provisions
    (`/us/usc/t16/s45f/c/5`) are extracted from it by XPath at request time rather
    than being stored separately.
    """

    identifier: str
    """Logical path, e.g. `/us/usc/t16/s45f`. Cross-release identity."""

    guid: str
    """The section's `@id`. Pins (section, release point) — never identity."""

    temporal_id: str | None
    """`@temporalId`, display only, never a key. Absent in USLM 1.0.15 output."""

    num: str | None
    """Rendered designator text, e.g. `§ 45f.`"""

    num_value: str | None
    """`<num @value>`, e.g. `45f` — the machine-readable designator."""

    heading: str | None
    status: str | None
    seq: int
    """0-based position in document order among the emitted sections of one file."""

    xml: str
    """The section element serialized verbatim, guids and all."""

    content_key: str = ""
    """`xml` with every `@id` removed — what storage hashes to dedupe across
    release points. Guids regenerate at every release point by design, so the raw
    XML of an unchanged section is never byte-identical between two of them and
    hashing `xml` deduplicates nothing (ADR-0007)."""

    text_hash: bytes = b""
    """`text_hash_of(plain_text())` — the whitespace-insensitive reading-text
    hash the version-change classifier compares (ADR-0074). Never a dedupe or
    identity key; `content_key` keeps that job."""

    notes_hash: bytes = b""
    """`notes_hash_of(notes_text())` — same role for the notes (ADR-0074)."""

    text_fingerprint: bytes = b""
    """The SHA-256 digest of the section's canonical text under the
    `usc-text-v1` profile of `verify-law-doc` (ADR-0127): the 32 bytes of the
    `sha256:` fingerprint a reader can recompute from a copy of the text."""

    source_credit: str | None = None
    notes: tuple[NoteRecord, ...] = ()
    guid_refs: tuple[GuidRef, ...] = ()
    """Every `@id` in the section, section's own included — feeds `guid_map`."""

    ancestors: tuple[tuple[str, str], ...] = ()
    """(level name, identifier) from title down to the section's parent, e.g.
    `(("title", "/us/usc/t16"), ("chapter", "/us/usc/t16/ch1"), ...)`. Headings are
    deliberately not captured: streaming prunes sibling `<num>`/`<heading>` nodes
    before later sections are reached, so heading text comes from the TOC pass."""

    schema_version: str = ""
    """e.g. `uslm-1.0.15` — carried so ingest can record it per title version."""


@dataclass(frozen=True, slots=True)
class StructureRecord:
    """One structural container above the section — chapter, subchapter, part, …

    Emitted by the TOC pass in document pre-order (parents before their children),
    which is the order a tree can be inserted in. Read off the *structural elements*
    rather than the `<toc>` element: structural markup is near-identical across USLM
    1.x and 2.x, while `<toc>` is one of the three things OLRC changed in 2.x
    (ADR-0006).
    """

    identifier: str
    """`/us/usc/t16/ch1/schVI`. Cross-release identity, same as a section's."""

    level: str
    """The element's local name: `title`, `chapter`, `subchapter`, `part`, `subpart`, …
    Deliberately free text, not an enum — the level vocabulary differs per title
    (Title 49 has `subtitle`, Title 16 does not) and per schema generation."""

    num: str | None
    num_value: str | None
    heading: str | None
    status: str | None
    """`reserved` and friends. Title 16's only `reserved` is on a subchapter, which
    is exactly why status can't be modelled as a section-only field (gotcha 13)."""

    guid: str | None
    """`@id` — pins (node, release point), like any other guid (ADR-0003)."""

    parent_identifier: str | None
    """None for the title root."""

    seq: int
    """Document order among siblings sharing a parent."""

    depth: int
    """0 for the title root; 1 for its children; … Cheap breadcrumb/indent hint."""


@dataclass(frozen=True, slots=True)
class DocumentMeta:
    """`<meta>` plus root attributes of one USLM title document."""

    identifier: str
    """Root `@identifier`, e.g. `/us/usc/t16`."""

    schema_version: str
    uslm_version: str
    doc_number: str | None = None
    doc_title: str | None = None
    doc_publication_name: str | None = None
    release_label: str | None = None
    """Parsed out of `docPublicationName` (`Online@119-102not101` -> `119-102not101`).
    None when the document is not a release-point publication — the USLM 2.x samples
    say only `Online`."""

    is_positive_law: bool | None = None
    created: str | None = None
    converter: str | None = None
    extra: dict[str, str] = field(default_factory=dict)
