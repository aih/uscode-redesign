"""The `UslmParser` protocol and the streaming machinery its implementations share.

CLAUDE.md architecture rule 2 says USLM element paths never appear outside a parser
implementation. `StreamingSectionParser` honours that by knowing no *USLM* element
names of its own: every one arrives from the subclass as an `ElementNames`
vocabulary, so `Uslm1Parser` and `Uslm2Parser` each own their schema knowledge in
full while sharing one memory-bounded traversal (CLAUDE.md gotcha 6 — Title 42 must
never be loaded as a whole tree). The one name spelled out below, `dc:title`, is
Dublin Core rather than USLM and is identical in both generations.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Iterator, Protocol

from lxml import etree

from ingest.detect import UslmVersion, XmlSource, open_source, sniff_schema
from ingest.records import (
    Apparatus,
    ApparatusNote,
    ApparatusParagraph,
    DocumentMeta,
    GuidRef,
    NoteRecord,
    NoteText,
    Reference,
    SectionRecord,
    StructureRecord,
    TextPart,
    TextBlock,
    TextStream,
    notes_hash_of,
    text_hash_of,
    utf16_length,
)

DC_NAMESPACE = "http://purl.org/dc/elements/1.1/"


@dataclass(frozen=True, slots=True)
class ElementNames:
    """The local element names one USLM generation uses for the things we extract.

    Supplied by each parser implementation — the streaming base has no defaults, so
    a schema change is a change to that parser's vocabulary and nothing else.
    """

    section: str
    num: str
    heading: str
    source_credit: str
    notes: str
    note: str
    quoted_content: str
    meta: str
    doc_number: str
    doc_publication_name: str
    structure: tuple[str, ...]
    """Structural container levels above the section, outermost first. Not every
    title uses every level (Title 16 has no `subtitle`), and the list is a
    vocabulary to *recognize*, not a hierarchy to enforce — the tree comes from the
    document, not from this order."""

    toc: str
    """The table-of-contents element — excluded from plain text (ADR-0069)."""

    text_blocks: tuple[str, ...]
    """Local names below the section that start a new line of plain text: the
    provision ladder (`subsection` … `subsubitem`), the leaf text carriers
    (`chapeau`, `content`, `continuation`, `proviso`, `p`), and table/list
    machinery. The partition follows the measured inline/block artifact of
    ADR-0040 (`docs/verification/inline-elements.json`): `num` and `heading` are
    deliberately absent so a provision's designator and heading share its first
    line. Matched by local name so USLM's XHTML-namespace table elements are
    covered without a second vocabulary."""

    text_run_on: tuple[str, ...]
    """The subset of `text_blocks` that keeps the printed Code's run-on form
    after a bare designator — the leaf text carriers, so `(1) assure the
    preservation…` stays one line while a sibling *provision* after a bare
    `<num>` still breaks."""

    text_spaced: tuple[str, ...]
    """Local names whose text joins the line with a space on either side:
    `num`, `heading`, table cells. Never the mid-word inline elements —
    `460<i>l</i>–3` must stay one word."""

    ref: str
    """The cross-reference element. Its `@href` is the machine-readable target
    a source credit names a law by; with `@idref` and the class
    `footnoteRef` it is a footnote's reference mark."""


@dataclass(slots=True)
class _StructureFrame:
    """An open structural element: identity known at `start`, text filled in later."""

    element: etree._Element
    identifier: str
    level: str
    status: str | None
    guid: str | None
    parent_identifier: str | None
    seq: int
    depth: int
    num: str | None = None
    num_value: str | None = None
    heading: str | None = None

    def to_record(self) -> StructureRecord:
        return StructureRecord(
            identifier=self.identifier,
            level=self.level,
            num=self.num,
            num_value=self.num_value,
            heading=self.heading,
            status=self.status,
            guid=self.guid,
            parent_identifier=self.parent_identifier,
            seq=self.seq,
            depth=self.depth,
        )


class UslmParser(Protocol):
    """What every USLM parser must provide. Consumers depend on this, not on 1.x/2.x."""

    uslm_version: ClassVar[UslmVersion]
    namespace: ClassVar[str]

    def parse_meta(self, source: XmlSource) -> DocumentMeta:
        """Read `<meta>` and root attributes without parsing the body."""
        ...

    def iter_sections(self, source: XmlSource) -> Iterator[SectionRecord]:
        """Yield one `SectionRecord` per real section, in document order."""
        ...

    def iter_structure(self, source: XmlSource) -> Iterator[StructureRecord]:
        """Yield the hierarchy above the sections, parents before children."""
        ...

    def count_section_elements(self, source: XmlSource) -> int:
        """Count every `<section>` element, quoted ones included (ADR-0005).

        Provenance manifests (PLAN §11.4) record this alongside the real count
        from `iter_sections`; the gap between them is the quoted-content
        exclusion and the sections another section's text sets out (ADR-0137),
        worth surfacing rather than only reporting one number.
        """
        ...

    def sections_set_out(self, fragment: str) -> tuple[str, ...]:
        """The `@identifier` of each `<section>` a section's own text sets out."""
        ...

    @classmethod
    def emptied_section(cls) -> str:
        """A `<section>` with nothing in it, as a stored fragment writes one."""
        ...


class StreamingSectionParser:
    """`iterparse`-based section extraction, parameterized by `ElementNames`."""

    uslm_version: ClassVar[UslmVersion]
    namespace: ClassVar[str]
    elements: ClassVar[ElementNames]

    # ------------------------------------------------------------------ public

    def parse_meta(self, source: XmlSource) -> DocumentMeta:
        schema = sniff_schema(source)
        meta_tag = self._q(self.elements.meta)
        with open_source(source) as handle:
            meta: etree._Element | None = None
            depth = 0
            for event, element in etree.iterparse(handle, events=("start", "end")):
                if event == "start":
                    depth += 1
                    if depth == 2 and element.tag != meta_tag:
                        break  # body reached without a <meta> — stop reading
                elif element.tag == meta_tag:
                    meta = element
                    break

        publication = self._text(meta, self.elements.doc_publication_name)
        return DocumentMeta(
            identifier=schema.identifier or "",
            schema_version=schema.schema_version,
            uslm_version=str(self.uslm_version),
            doc_number=self._text(meta, self.elements.doc_number),
            doc_title=self._text(meta, "title", namespace=DC_NAMESPACE),
            doc_publication_name=publication,
            release_label=self._release_label(publication),
            **self._meta_extras(meta),
        )

    def iter_sections(self, source: XmlSource) -> Iterator[SectionRecord]:
        schema_version = sniff_schema(source).schema_version
        section_tag = self._q(self.elements.section)
        quoted_tag = self._q(self.elements.quoted_content)
        seq = 0

        with open_source(source) as handle:
            for _event, element in etree.iterparse(
                handle, events=("end",), tag=section_tag
            ):
                if not self._is_real_section(element, quoted_tag, section_tag):
                    # A section quoted inside another section's amendment text, one
                    # set out inside another section's own text, or a stray section
                    # with no identity. Leave the element in place: its end event
                    # fires before the enclosing real section's, and the enclosing
                    # section's XML must stay verbatim.
                    continue
                yield self._build_record(element, seq, schema_version)
                seq += 1
                self._prune(element)

    def iter_structure(self, source: XmlSource) -> Iterator[StructureRecord]:
        """Stream the structural skeleton: title → chapter → subchapter → part → …

        Both events are needed, and for opposite reasons. A node's *identity* is
        known at `start`, which is also where document pre-order is fixed; its
        `<num>`/`<heading>` are only complete at their own `end`. Waiting for the
        structural element's own `end` — the obvious reading of "parse chapters" —
        would buffer an entire chapter of sections in memory, which Title 42 does
        not forgive (CLAUDE.md gotcha 6). So: open a frame at `start`, fill it from
        `num`/`heading` end events, close it at `end`, and prune the finished
        sections as they go by.

        Frames are collected in `start` order, which *is* document pre-order, and
        yielded once the file is exhausted — a node isn't complete until its
        heading arrives, and a tree has to be inserted parents-first. Only the
        skeleton is held (569 nodes for all of Title 16), never section bodies.
        """
        structure_tags = {self._q(name) for name in self.elements.structure}
        num_tag = self._q(self.elements.num)
        heading_tag = self._q(self.elements.heading)
        quoted_tag = self._q(self.elements.quoted_content)
        section_tag = self._q(self.elements.section)
        notes_tag = self._q(self.elements.notes)

        stack: list[_StructureFrame] = []
        frames: list[_StructureFrame] = []
        sibling_seq: dict[str | None, int] = {}
        quoted_depth = 0

        with open_source(source) as handle:
            for event, element in etree.iterparse(handle, events=("start", "end")):
                tag = element.tag
                if event == "start":
                    if tag == quoted_tag:
                        quoted_depth += 1
                    elif (
                        quoted_depth == 0
                        and tag in structure_tags
                        and element.get("identifier")
                    ):
                        parent = stack[-1].identifier if stack else None
                        seq = sibling_seq.get(parent, 0)
                        sibling_seq[parent] = seq + 1
                        frame = _StructureFrame(
                            element=element,
                            identifier=element.get("identifier") or "",
                            level=etree.QName(element).localname,
                            status=element.get("status"),
                            guid=element.get("id"),
                            parent_identifier=parent,
                            seq=seq,
                            depth=len(stack),
                        )
                        stack.append(frame)
                        frames.append(frame)
                    continue

                if tag == quoted_tag:
                    quoted_depth -= 1
                elif quoted_depth:
                    continue
                elif stack and tag in (num_tag, heading_tag):
                    if element.getparent() is stack[-1].element:
                        if tag == num_tag:
                            stack[-1].num = self._label(element)
                            stack[-1].num_value = element.get("value")
                        else:
                            stack[-1].heading = self._label(element)
                elif tag in (section_tag, notes_tag):
                    self._prune(element)  # the bulk of the document, already read
                elif stack and element is stack[-1].element:
                    self._prune(stack.pop().element)

        for frame in frames:
            yield frame.to_record()

    def count_section_elements(self, source: XmlSource) -> int:
        tag = self._q(self.elements.section)
        count = 0
        with open_source(source) as handle:
            for _event, element in etree.iterparse(handle, events=("end",), tag=tag):
                count += 1
                element.clear()
        return count

    def plain_text(self, fragment: str | etree._Element) -> str:
        """Body text of a stored section fragment, one line per block (ADR-0069).

        Excludes `<notes>`/`<note>`, `<sourceCredit>` and `<toc>`; every
        `text_blocks` element starts a new line; a provision's `<num>` and
        `<heading>` share its first line. `<quotedContent>` text is kept — it is
        body text — as a block of its own unless it sits inside a sentence, the
        same per-occurrence test ADR-0040 measured the partition with. Elements
        are matched by local name, so XHTML-namespace table markup needs no
        second vocabulary. Whitespace collapses within each line and empty lines
        are dropped.

        Accepts the serialized fragment or an already-parsed element, so a
        caller extracting body and notes from one fragment parses it once.
        """
        root = etree.fromstring(fragment) if isinstance(fragment, str) else fragment
        parts: list[str] = []
        self._emit_text(root, parts, self._text_skip_locals(), self._text_block_locals())
        return self._join_text(parts)

    def notes_text(self, fragment: str | etree._Element) -> tuple[NoteText, ...]:
        """Each note of a stored section fragment as plain text (ADR-0069).

        Walks the same containers as `_collect_notes`. A note's own heading is
        reported in `heading` and left out of `text`.
        """
        root = etree.fromstring(fragment) if isinstance(fragment, str) else fragment
        collected: list[NoteText] = []
        note_tag = self._q(self.elements.note)
        notes_tag = self._q(self.elements.notes)
        for child in root:
            if child.tag == note_tag:
                collected.append(self._note_text(child))
            elif child.tag == notes_tag:
                collected.extend(
                    self._note_text(note) for note in child if note.tag == note_tag
                )
        return tuple(collected)

    def text_stream(self, fragment: str | etree._Element) -> TextStream:
        """The text nodes of a stored section fragment in document order (ADR-0101).

        Every text node outside `<sourceCredit>` and `<notes>`, concatenated with
        nothing normalized: no whitespace collapsed, no line breaks added. The
        reader renders the same nodes in the same order, so an offset into this
        string is a position on the page. `plain_text()` is the reading text;
        this is the addressing text, and the two differ in whitespace and in
        that a footnote's body stays here where the source writes it.

        `blocks` are the elements carrying an `@identifier`, the section first,
        in document order; `parts` are each provision's designator and heading,
        and the footnote marks and bodies.
        """
        root = etree.fromstring(fragment) if isinstance(fragment, str) else fragment
        skip = self._stream_skip_locals()
        parts: list[str] = []
        blocks: list[list[object]] = []
        marked: list[TextPart] = []
        position = 0

        def emit(text: str | None) -> None:
            nonlocal position
            if text:
                parts.append(text)
                position += utf16_length(text)

        def walk(element: etree._Element, owner: str | None) -> None:
            local = self._local_name(element)
            if local is None or local in skip:
                return
            identifier = element.get("identifier")
            block: list[object] | None = None
            if identifier:
                block = [identifier, position, position]
                blocks.append(block)
            start = position
            emit(element.text)
            for child in element:
                walk(child, identifier)
                emit(child.tail)
            if block is not None:
                block[2] = position
            part = self._part_of(element, local, owner)
            if part is not None:
                marked.append(TextPart(part[0], part[1], start, position))

        walk(root, None)
        return TextStream(
            text="".join(parts),
            blocks=tuple(TextBlock(str(b[0]), int(b[1]), int(b[2])) for b in blocks),  # type: ignore[call-overload]
            parts=tuple(sorted(marked, key=lambda p: (p.start, -p.end))),
        )

    def apparatus(self, fragment: str | etree._Element) -> Apparatus:
        """A section's source credit and notes, with their references (ADR-0101).

        The notes are the ones `notes_text()` reports, in the same order, and a
        note's paragraphs are the lines of its `text` there, so a pointer of
        (note index, paragraph index) names the same words in both.
        """
        root = etree.fromstring(fragment) if isinstance(fragment, str) else fragment
        credit = root.find(self._q(self.elements.source_credit))
        notes: list[ApparatusNote] = []
        for index, note in enumerate(self._note_elements(root)):
            notes.append(
                ApparatusNote(
                    index=index,
                    topic=note.get("topic"),
                    role=note.get("role"),
                    heading=self._normalize(note.find(self._q(self.elements.heading))),
                    paragraphs=self._note_paragraphs(note),
                )
            )
        return Apparatus(
            credit=self._normalize(credit) or "",
            credit_refs=self._references(credit),
            notes=tuple(notes),
        )

    def sections_set_out(self, fragment: str | etree._Element) -> tuple[str, ...]:
        """The `@identifier` of each `<section>` a section's own text sets out,
        outside quoted text, in document order (ADR-0137)."""
        root = (
            fragment
            if isinstance(fragment, etree._Element)
            else etree.fromstring(fragment.encode("utf-8"))
        )
        section_tag = self._q(self.elements.section)
        quoted_tag = self._q(self.elements.quoted_content)
        found: list[str] = []
        for element in root.iter(section_tag):
            identifier = element.get("identifier")
            if element is root or not identifier:
                continue
            if any(a.tag == quoted_tag for a in element.iterancestors()):
                continue
            found.append(identifier)
        return tuple(found)

    @classmethod
    def emptied_section(cls) -> str:
        """What a stored fragment holds in place of a section it set out, when
        the fragment was stored before ADR-0137: the element with nothing in
        it. The loader then emitted such a section as a record of its own and
        cleared it, with everything before it in its parent, before the
        enclosing section was read."""
        return f"<{cls.elements.section}/>"

    def labels(self, fragment: str | etree._Element) -> tuple[str | None, str | None]:
        """The designator and the heading of a stored section fragment, as
        `iter_sections` reports them in `num` and `heading` (ADR-0113)."""
        root = etree.fromstring(fragment) if isinstance(fragment, str) else fragment
        return (
            self._label(root.find(self._q(self.elements.num))),
            self._label(root.find(self._q(self.elements.heading))),
        )

    # ----------------------------------------------------------------- hooks

    def _meta_extras(self, meta: etree._Element | None) -> dict[str, object]:
        """Schema-specific `<meta>` fields. Overridden by each implementation."""
        return {}

    def _is_footnote(self, element: etree._Element, local: str) -> bool:
        """Whether `element` is a footnote's body. Each generation writes it
        differently, so each implementation answers."""
        return False

    # --------------------------------------------------------------- internals

    def _stream_skip_locals(self) -> frozenset[str]:
        # Unlike `_text_skip_locals`, `note` is absent: a footnote, and a note
        # the source sets among the provisions, are on the page where they sit.
        return frozenset(
            (
                self.elements.source_credit,
                self.elements.notes,
                self.elements.meta,
                self.elements.toc,
                self.elements.doc_number,
                self.elements.doc_publication_name,
            )
        )

    def _part_of(
        self, element: etree._Element, local: str, owner: str | None
    ) -> tuple[str, str] | None:
        """What part of the stream `element` is, if it is one. `owner` is its
        parent's `@identifier`: a designator or heading counts only as the
        direct child of a provision, which leaves out those of quoted text."""
        if self._is_footnote(element, local):
            return ("footnote", element.get("id") or "")
        if self._is_footnote_ref(element, local) and element.get("idref"):
            return ("footnote-ref", element.get("idref") or "")
        if owner and local == self.elements.num:
            return ("num", owner)
        if owner and local == self.elements.heading:
            return ("heading", owner)
        return None

    def _note_elements(self, root: etree._Element) -> list[etree._Element]:
        """The notes of a section, in the order `_collect_notes` walks them."""
        note_tag = self._q(self.elements.note)
        notes_tag = self._q(self.elements.notes)
        found: list[etree._Element] = []
        for child in root:
            if child.tag == note_tag:
                found.append(child)
            elif child.tag == notes_tag:
                found.extend(note for note in child if note.tag == note_tag)
        return found

    def _references(self, element: etree._Element | None) -> tuple[Reference, ...]:
        if element is None:
            return ()
        return tuple(
            Reference(href=ref.get("href") or "", text=" ".join("".join(ref.itertext()).split()))
            for ref in element.iter(self._q(self.elements.ref))
            if ref.get("href")
        )

    def _note_paragraphs(self, note: etree._Element) -> tuple[ApparatusParagraph, ...]:
        """The lines of `_note_text(note).text`, each with the references in it."""
        skip = frozenset((self.elements.toc,))
        blocks = self._text_block_locals()
        heading_tag = self._q(self.elements.heading)
        ref_tag = self._q(self.elements.ref)
        parts: list[str] = []
        marks: list[tuple[int, Reference]] = []
        if note.text:
            parts.append(note.text)
        for child in note:
            if child.tag != heading_tag:
                # One child at a time, so each reference can be placed on the
                # line it falls in: the references of a child whose text all
                # lands on one line belong to that line, and a child that
                # spans several is walked reference by reference.
                before = len(parts)
                self._emit_text(child, parts, skip, blocks)
                emitted = "".join(parts[before:])
                refs = [r for r in child.iter(ref_tag) if r.get("href")]
                if refs:
                    offset = len("".join(parts[:before]))
                    cursor = 0
                    for ref in refs:
                        text = "".join(ref.itertext())
                        found = emitted.find(text, cursor) if text else -1
                        at = found if found >= 0 else cursor
                        cursor = at + len(text) if found >= 0 else cursor
                        marks.append(
                            (
                                offset + at,
                                Reference(href=ref.get("href") or "", text=" ".join(text.split())),
                            )
                        )
            if child.tail:
                parts.append(child.tail)
        raw = "".join(parts)
        paragraphs: list[tuple[str, list[Reference]]] = []
        line_of: dict[int, int] = {}
        for number, line in enumerate(raw.split("\n")):
            collapsed = " ".join(line.split())
            if collapsed:
                line_of[number] = len(paragraphs)
                paragraphs.append((collapsed, []))
        for offset, reference in marks:
            raw_line = raw.count("\n", 0, offset)
            # A reference whose own line came out empty goes to the next line
            # that did not (there is always its own text, so this is a guard).
            while raw_line not in line_of and raw_line < len(raw):
                raw_line += 1
            if raw_line in line_of:
                paragraphs[line_of[raw_line]][1].append(reference)
        return tuple(ApparatusParagraph(text, tuple(refs)) for text, refs in paragraphs)

    def _q(self, local_name: str, namespace: str | None = None) -> str:
        return f"{{{namespace or self.namespace}}}{local_name}"

    def _is_real_section(
        self, element: etree._Element, quoted_tag: str, section_tag: str
    ) -> bool:
        """Whether a `<section>` is a section of the Code.

        One inside `<quotedContent>` is text an amending act quotes (ADR-0005).
        One inside another `<section>` is text that section sets out: 25 U.S.C.
        5329(c) prints a model agreement whose "SECTION 1." the source marks up
        as a `<section>` with the identifier `/us/usc/t25/s1` (ADR-0137).
        Neither is stored or counted, and each stays in its enclosing
        section's XML.
        """
        if not element.get("identifier"):
            return False
        return not any(a.tag in (quoted_tag, section_tag) for a in element.iterancestors())

    def _build_record(
        self, element: etree._Element, seq: int, schema_version: str
    ) -> SectionRecord:
        identifier = element.get("identifier")
        assert identifier is not None  # guaranteed by _is_real_section
        num = element.find(self._q(self.elements.num))
        return SectionRecord(
            identifier=identifier,
            guid=element.get("id") or "",
            temporal_id=element.get("temporalId"),
            num=self._label(num),
            num_value=num.get("value") if num is not None else None,
            heading=self._label(element.find(self._q(self.elements.heading))),
            status=element.get("status"),
            seq=seq,
            xml=etree.tostring(element, encoding="unicode", with_tail=False),
            content_key=self._content_key(element),
            # Computed here, while the element is still in hand — the streaming
            # loop clears it right after this record is yielded (gotcha 6), and
            # the backfill path recomputes the same values from the stored
            # fragment via `plain_text()`/`notes_text()` (ADR-0074).
            text_hash=text_hash_of(self.plain_text(element)),
            notes_hash=notes_hash_of(self.notes_text(element)),
            source_credit=self._normalize(
                element.find(self._q(self.elements.source_credit))
            ),
            notes=self._collect_notes(element),
            guid_refs=self._collect_guids(element, identifier),
            ancestors=self._collect_ancestors(element),
            schema_version=schema_version,
        )

    def _content_key(self, element: etree._Element) -> str:
        """The section's XML with every `@id` guid removed — the dedupe key.

        Guids are regenerated at every release point *by design* (ADR-0003), so the
        raw XML of an untouched section changes at every one of the ~324 release
        points. Hashing it deduped nothing at all: measured across 119-99 and
        119-102not101, 0 of 5,095 Title 16 sections had identical raw XML, while
        5,093 were identical once guids were dropped and exactly 2 had really been
        amended (ADR-0007).

        Removing the attributes in place and restoring them avoids copying the
        subtree; only `@id` is touched, so everything else — including whitespace —
        still participates in the hash.
        """
        removed = [(node, node.attrib.pop("id")) for node in element.iter() if "id" in node.attrib]
        try:
            return etree.tostring(element, encoding="unicode", with_tail=False)
        finally:
            for node, guid in removed:
                node.set("id", guid)

    def _collect_notes(self, element: etree._Element) -> tuple[NoteRecord, ...]:
        note_tag = self._q(self.elements.note)
        notes_tag = self._q(self.elements.notes)
        collected: list[NoteRecord] = []
        for child in element:
            if child.tag == note_tag:
                collected.append(self._note_record(child))
            elif child.tag == notes_tag:
                collected.extend(
                    self._note_record(note) for note in child if note.tag == note_tag
                )
        return tuple(collected)

    def _note_record(self, note: etree._Element) -> NoteRecord:
        return NoteRecord(
            topic=note.get("topic"),
            role=note.get("role"),
            heading=self._normalize(note.find(self._q(self.elements.heading))),
            xml=etree.tostring(note, encoding="unicode", with_tail=False),
        )

    def _note_text(self, note: etree._Element) -> NoteText:
        skip = frozenset((self.elements.toc,))
        blocks = self._text_block_locals()
        heading_tag = self._q(self.elements.heading)
        parts: list[str] = []
        if note.text:
            parts.append(note.text)
        for child in note:
            if child.tag != heading_tag:
                self._emit_text(child, parts, skip, blocks)
            if child.tail:
                parts.append(child.tail)
        return NoteText(
            topic=note.get("topic"),
            role=note.get("role"),
            heading=self._normalize(note.find(heading_tag)),
            text=self._join_text(parts),
        )

    def _text_skip_locals(self) -> frozenset[str]:
        return frozenset(
            (
                self.elements.notes,
                self.elements.note,
                self.elements.source_credit,
                self.elements.toc,
            )
        )

    def _text_block_locals(self) -> frozenset[str]:
        # Quoted sections and structural levels can appear inside
        # <quotedContent>, so the whole recognized vocabulary breaks lines.
        return frozenset(
            (
                *self.elements.text_blocks,
                *self.elements.structure,
                self.elements.section,
                self.elements.quoted_content,
            )
        )

    def _emit_text(
        self,
        element: etree._Element,
        parts: list[str],
        skip: frozenset[str],
        blocks: frozenset[str],
    ) -> None:
        local = self._local_name(element)
        if local is None or local in skip:
            return  # the subtree; its tail belongs to the parent and stays
        block = local in blocks and not (
            local == self.elements.quoted_content and self._in_running_prose(element)
        )
        spaced = local in self.elements.text_spaced
        if block and not (
            local in self.elements.text_run_on and self._runs_on_from_num(element)
        ):
            parts.append("\n")
        elif spaced:
            parts.append(" ")
        if element.text:
            parts.append(element.text)
        for child in element:
            self._emit_text(child, parts, skip, blocks)
            if child.tail:
                parts.append(child.tail)
        if block:
            parts.append("\n")
        elif spaced:
            parts.append(" ")

    def _runs_on_from_num(self, element: etree._Element) -> bool:
        """True when everything before `element` in its parent is the bare
        `<num>` — the unheaded-provision case, where the printed Code runs the
        designator and the text together (`(1) assure the preservation…`). A
        heading before the block keeps the break, so a headed provision still
        reads `(a) Statement of purpose` with its text below (ADR-0069)."""
        parent = element.getparent()
        if parent is None or (parent.text or "").strip():
            return False
        saw_num = False
        for sibling in element.itersiblings(preceding=True):
            if (sibling.tail or "").strip():
                return False
            local = self._local_name(sibling)
            if local is None:
                continue
            if local != self.elements.num:
                return False
            saw_num = True
        return saw_num

    @staticmethod
    def _local_name(element: etree._Element) -> str | None:
        """Local name, or None for non-elements (comments, PIs)."""
        tag = element.tag
        if not isinstance(tag, str):
            return None
        return etree.QName(tag).localname

    @staticmethod
    def _in_running_prose(element: etree._Element) -> bool:
        """A non-whitespace text node immediately beside the element — the test
        `scripts/inline_elements.py` counts with (ADR-0040)."""
        previous = element.getprevious()
        if previous is not None:
            before = previous.tail
        else:
            parent = element.getparent()
            before = parent.text if parent is not None else None
        return bool((before or "").strip()) or bool((element.tail or "").strip())

    @staticmethod
    def _join_text(parts: list[str]) -> str:
        lines = ("".join(parts)).split("\n")
        collapsed = (" ".join(line.split()) for line in lines)
        return "\n".join(line for line in collapsed if line)

    def _collect_guids(
        self, element: etree._Element, section_identifier: str
    ) -> tuple[GuidRef, ...]:
        """Every `@id` in the section with the identifier it is found under.

        An element inside a `<section>` the section sets out (ADR-0137) is
        recorded under the provision that holds that section, and not under
        its own `@identifier`: the source writes `/us/usc/t25/s1/a/1` on a
        paragraph of 25 U.S.C. 5329, and that path leads to 25 U.S.C. 1.
        """
        section_tag = self._q(self.elements.section)
        refs: list[GuidRef] = []
        stack: list[tuple[etree._Element, str, bool]] = [(element, section_identifier, False)]
        while stack:
            current, inherited, set_out = stack.pop()
            set_out = set_out or (current is not element and current.tag == section_tag)
            identifier = inherited if set_out else current.get("identifier") or inherited
            guid = current.get("id")
            if guid:
                refs.append(GuidRef(guid=guid, identifier=identifier))
            stack.extend((child, identifier, set_out) for child in reversed(current))
        return tuple(refs)

    def _collect_ancestors(self, element: etree._Element) -> tuple[tuple[str, str], ...]:
        chain: list[tuple[str, str]] = []
        for ancestor in element.iterancestors():
            if ancestor.getparent() is None:
                break  # the document element repeats the title's identifier
            identifier = ancestor.get("identifier")
            if identifier:
                chain.append((etree.QName(ancestor).localname, identifier))
        chain.reverse()
        return tuple(chain)

    @staticmethod
    def _prune(element: etree._Element) -> None:
        """Free the emitted section and everything before it in its parent."""
        element.clear()
        parent = element.getparent()
        if parent is None:
            return
        while element.getprevious() is not None:
            del parent[0]

    def _text(
        self, parent: etree._Element | None, local_name: str, namespace: str | None = None
    ) -> str | None:
        if parent is None:
            return None
        return self._normalize(parent.find(self._q(local_name, namespace)))

    @staticmethod
    def _normalize(element: etree._Element | None) -> str | None:
        """Full text of `element`, whitespace-collapsed; None when absent or empty."""
        if element is None:
            return None
        text = " ".join("".join(element.itertext()).split())
        return text or None

    def _is_footnote_ref(self, element: etree._Element, local: str) -> bool:
        """Whether `element` is a footnote's reference mark, the raised number
        in the text. Both generations write it as `<ref class="footnoteRef">`."""
        return (
            local == self.elements.ref
            and "footnoteRef" in (element.get("class") or "").split()
        )

    def _label(self, element: etree._Element | None) -> str | None:
        """Text of a designator or a heading, whitespace-collapsed, without the
        footnotes set in it: neither a reference mark nor a note's own text
        (ADR-0113). None when absent or empty.

        The source writes a footnote beside its first mark, inside whatever
        element the mark is in, so the full text of a footnoted heading is
        `Small Unmanned 11 So in original. … aircraft safety standards`. The
        heading is `Small Unmanned aircraft safety standards`; the note is in
        the section's XML, where the reader shows it."""
        if element is None:
            return None
        parts: list[str] = []
        self._label_text(element, parts)
        text = " ".join("".join(parts).split())
        return text or None

    def _label_text(self, element: etree._Element, parts: list[str]) -> None:
        if element.text:
            parts.append(element.text)
        for child in element:
            # A comment or processing instruction has no text of its own here,
            # as in `itertext()`; what follows it does.
            if isinstance(child.tag, str):
                local = etree.QName(child).localname
                if not (
                    self._is_footnote(child, local)
                    or self._is_footnote_ref(child, local)
                ):
                    self._label_text(child, parts)
            if child.tail:
                parts.append(child.tail)

    @staticmethod
    def _release_label(publication_name: str | None) -> str | None:
        if not publication_name or "@" not in publication_name:
            return None
        return publication_name.split("@", 1)[1] or None
