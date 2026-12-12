"""A section's text as the model reads it and as the checks address it.

The text stream (ADR-0101) is cut at every provision boundary into segments,
each belonging to the innermost provision that holds it. A segment's *view* is
what the model is shown: whitespace collapsed, a footnote replaced by a marker.
Every character of a view knows the range of the stream it stands for, so a
quotation the model returns becomes a range of the stream, or fails to.

Offsets here are Python string indices (code points). `Offsets` converts to and
from the UTF-16 code units a layer file and a browser count in.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass

from ingest.records import TextStream

#: Characters a model tends to retype in their plain form. Folding is one
#: character for one, so an index into a folded string is an index into the
#: original.
_FOLD = {
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "‘": "'", "’": "'", "‚": "'", "′": "'",
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-",
}  # fmt: skip


def fold(text: str) -> str:
    """`text` with typographic quotes, dashes and spaces in their plain form."""
    return "".join(" " if ch.isspace() else _FOLD.get(ch, ch) for ch in text)


def squeeze(text: str) -> str:
    """`text` with each run of whitespace as one space and none at the ends."""
    return " ".join(text.split())


class Offsets:
    """Between code points and UTF-16 code units in one string."""

    def __init__(self, text: str) -> None:
        self._astral = [i for i, ch in enumerate(text) if ord(ch) > 0xFFFF]
        self._astral_units = [cp + n for n, cp in enumerate(self._astral)]

    def to_utf16(self, index: int) -> int:
        return index + bisect_left(self._astral, index)

    def to_index(self, unit: int) -> int:
        return unit - bisect_right(self._astral_units, unit - 1)


class QuoteError(ValueError):
    """A quotation that does not name one place in its segment."""


@dataclass(frozen=True)
class Footnote:
    key: str
    """`F1`, `F2`, … in order of first appearance."""

    ref: str
    """The footnote's id in the source."""

    text: str
    ranges: tuple[tuple[int, int], ...]
    """Every range of the stream that is this footnote: its marks and its body."""


@dataclass(frozen=True)
class Segment:
    key: str
    """`S1`, `S2`, … for running text and `H1`, `H2`, … for headings, each in
    document order."""

    role: str
    """`text` or `heading`."""

    block: str
    """The `key` of the innermost provision holding the segment."""

    start: int
    end: int
    extent: tuple[int, int]
    """The whole range the segment stands for, with the whitespace around its
    words: `start` and `end` are the words alone."""

    holes: tuple[tuple[int, int], ...]
    """Ranges inside the segment that are not its own: a heading or a footnote
    inside running text, the section's own number."""

    view: str
    starts: tuple[int, ...]
    ends: tuple[int, ...]
    plain: str
    """The view without footnote markers, for a quotation typed across one."""

    plain_starts: tuple[int, ...]
    plain_ends: tuple[int, ...]

    def locate(self, quote: str, within: str | None = None) -> tuple[int, int]:
        """The stream range `quote` names, or `QuoteError`.

        `quote` has to occur exactly once in the segment, or exactly once in
        `within`, which then has to occur exactly once in the segment. Where
        `within` holds `quote` more than once and ends with it, the place is
        the end of `within` (ADR-0124): the letter “s” of “Copyrights” in
        “as the Register of Copyrights”.
        """
        wanted = fold(squeeze(quote))
        if not wanted:
            raise QuoteError("empty quotation")
        frame = fold(squeeze(within)) if within else None
        last: QuoteError | None = None
        for view, starts, ends in (
            (self.view, self.starts, self.ends),
            (self.plain, self.plain_starts, self.plain_ends),
        ):
            try:
                at = _find_once(fold(view), wanted, frame)
            except QuoteError as error:
                last = error
                continue
            return starts[at], ends[at + len(wanted) - 1]
        assert last is not None
        raise last


def _find_once(haystack: str, wanted: str, frame: str | None) -> int:
    base = 0
    if frame is not None:
        base = haystack.find(frame)
        if base < 0:
            raise QuoteError(f"`within` is not in the segment: {frame!r}")
        if haystack.find(frame, base + 1) >= 0:
            raise QuoteError(f"`within` occurs more than once in the segment: {frame!r}")
        haystack = frame
    at = haystack.find(wanted)
    if at < 0:
        where = "`within`" if frame is not None else "the segment"
        raise QuoteError(f"quotation is not in {where}: {wanted!r}")
    if haystack.find(wanted, at + 1) >= 0:
        if frame is not None and frame.endswith(wanted):
            return base + len(frame) - len(wanted)
        if frame is not None:
            raise QuoteError(
                f"quotation occurs more than once in `within`, which does not end with it: {wanted!r}"
            )
        raise QuoteError(f"quotation occurs more than once in the segment: {wanted!r}")
    return base + at


@dataclass(frozen=True)
class Block:
    key: str
    """The name the block has in this section: its `@identifier`, or
    `…/j~2` for the second provision the section holds under one
    identifier (16 U.S.C. 460cc–2 has two subsections (j))."""

    identifier: str
    start: int
    end: int
    parent: str | None
    """The `key` of the block around this one."""


@dataclass(frozen=True)
class SectionText:
    """The text stream with its segments, provisions and footnotes."""

    identifier: str
    text: str
    blocks: tuple[Block, ...]
    segments: tuple[Segment, ...]
    footnotes: tuple[Footnote, ...]
    number: tuple[int, int] | None
    """The range of the section's own designator (`§ 1681.`), which is the
    Code's and is never shown to the model."""

    def short(self, block: str) -> str:
        """A provision's path below the section: `a/6/A`, or `.` for the section."""
        if block == self.identifier:
            return "."
        return block[len(self.identifier) + 1 :] if block.startswith(self.identifier + "/") else block

    def block_named(self, short: str) -> Block | None:
        wanted = self.identifier if short in (".", "") else f"{self.identifier}/{short.strip('/')}"
        for block in self.blocks:
            if block.key == wanted:
                return block
        return None

    def segment(self, key: str) -> Segment | None:
        for segment in self.segments:
            if segment.key == key:
                return segment
        return None

    def footnote_ranges(self) -> list[tuple[int, int]]:
        """Every footnote range, merged and in order."""
        return merge(r for note in self.footnotes for r in note.ranges)


def merge(ranges) -> list[tuple[int, int]]:  # type: ignore[no-untyped-def]
    merged: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        elif end > start:
            merged.append((start, end))
    return merged


def subtract(span: tuple[int, int], holes) -> list[tuple[int, int]]:  # type: ignore[no-untyped-def]
    """`span` with every hole cut out of it, as the pieces left."""
    pieces: list[tuple[int, int]] = []
    cursor, end = span
    for hole_start, hole_end in merge(holes):
        if hole_end <= cursor or hole_start >= end:
            continue
        if hole_start > cursor:
            pieces.append((cursor, hole_start))
        cursor = max(cursor, hole_end)
    if cursor < end:
        pieces.append((cursor, end))
    return pieces


def section_text(identifier: str, stream: TextStream) -> SectionText:
    text = stream.text
    offsets = Offsets(text)
    # A section can hold two provisions under one identifier; the second is
    # named `…~2` here so that each can be given its own source.
    times: dict[str, int] = {}
    spans: list[tuple[str, int, int]] = []
    named: list[str] = []
    for block in stream.blocks:
        times[block.identifier] = times.get(block.identifier, 0) + 1
        count = times[block.identifier]
        key = block.identifier if count == 1 else f"{block.identifier}~{count}"
        spans.append((key, offsets.to_index(block.start), offsets.to_index(block.end)))
        named.append(block.identifier)

    # Parents, by nesting: blocks arrive in document order.
    blocks: list[Block] = []
    stack: list[tuple[str, int, int]] = []
    for (name, start, end), original in zip(spans, named):
        while stack and not (stack[-1][1] <= start and end <= stack[-1][2]):
            stack.pop()
        blocks.append(Block(name, original, start, end, stack[-1][0] if stack else None))
        stack.append((name, start, end))

    def holder(original: str, start: int, end: int) -> str:
        """The key of the innermost block with this identifier around a range."""
        found = original
        for block in blocks:
            if block.identifier == original and block.start <= start and end <= block.end:
                found = block.key
        return found

    # Footnotes: one per id, with every mark and the body. Headings, and the
    # section's own number.
    keys: dict[str, str] = {}
    ranges: dict[str, list[tuple[int, int]]] = {}
    bodies: dict[str, str] = {}
    notes: list[_Hole] = []
    headings: list[tuple[int, int, str]] = []
    number: tuple[int, int] | None = None
    for part in stream.parts:
        start, end = offsets.to_index(part.start), offsets.to_index(part.end)
        if part.kind in ("footnote", "footnote-ref"):
            key = keys.setdefault(part.ref, f"F{len(keys) + 1}")
            ranges.setdefault(part.ref, []).append((start, end))
            if part.kind == "footnote":
                bodies[part.ref] = squeeze(text[start:end])
            notes.append((start, end, "marker" if part.kind == "footnote-ref" else "skip", key))
        elif part.kind == "heading" and end > start:
            headings.append((start, end, holder(part.ref, start, end)))
        elif part.kind == "num" and part.ref == identifier and number is None:
            number = (start, end)
    footnotes = tuple(
        Footnote(key=key, ref=ref, text=bodies.get(ref, ""), ranges=tuple(sorted(ranges[ref])))
        for ref, key in keys.items()
    )
    holes: list[_Hole] = sorted(
        notes
        + [(start, end, "gap", "") for start, end, _ in headings]
        + ([(number[0], number[1], "skip", "")] if number else [])
    )

    # Running text: the stream cut at every block boundary, headings left out.
    cuts = sorted({0, len(text), *(s for _, s, _ in spans), *(e for _, _, e in spans)})
    found: list[tuple[int, str, str, tuple[int, int], _Built]] = []
    for start, end in zip(cuts, cuts[1:]):
        owner = identifier
        for name, block_start, block_end in spans:
            if block_start <= start and end <= block_end:
                owner = name  # the last such block in document order is the innermost
        built = _view(text, start, end, holes)
        if built is not None:
            found.append((built[0], "text", owner, (start, end), built))
    for start, end, owner in headings:
        built = _view(text, start, end, sorted(notes))
        if built is None:
            continue
        # A heading is listed ahead of the running text it sits inside, the way
        # the page reads: the heading, then "(a) No person …".
        around = [item[0] for item in found if item[1] == "text" and item[4][0] <= start < item[4][1]]
        found.append((min(around, default=built[0]), "heading", owner, (start, end), built))
    found.sort(key=lambda item: (item[0], item[1] != "heading"))

    segments: list[Segment] = []
    counts = {"text": 0, "heading": 0}
    for _, role, owner, extent, built in found:
        counts[role] += 1
        key = f"{'S' if role == 'text' else 'H'}{counts[role]}"
        seg_start, seg_end, view, starts, ends, plain, plain_starts, plain_ends = built
        inside = tuple(
            (max(a, extent[0]), min(b, extent[1]))
            for a, b, _mode, _key in (holes if role == "text" else notes)
            if a < extent[1] and b > extent[0]
        )
        segments.append(
            Segment(key, role, owner, seg_start, seg_end, extent, inside, view, starts, ends, plain, plain_starts, plain_ends)
        )
    return SectionText(identifier, text, tuple(blocks), tuple(segments), footnotes, number)


_Hole = tuple[int, int, str, str]
"""(start, end, mode, key). `marker` shows `[^key]`, `gap` shows one space, and
`skip` shows nothing."""

_Built = tuple[int, int, str, tuple[int, ...], tuple[int, ...], str, tuple[int, ...], tuple[int, ...]]


def _view(text: str, start: int, end: int, holes: list[_Hole]) -> _Built | None:
    """One segment's two views with their maps back to the stream."""
    inside = [h for h in holes if h[0] < end and h[1] > start]
    chars: list[tuple[str, int, int, bool]] = []  # (character, start, end, is a marker)
    index = start
    while index < end:
        hole = next((h for h in inside if h[0] <= index < h[1]), None)
        if hole is None:
            chars.append((text[index], index, index + 1, False))
            index += 1
            continue
        hole_start, hole_end, mode, key = hole
        if mode == "marker":
            # A mark and the body printed straight after it are one group.
            group_end = hole_end
            for later in inside:
                if later[0] == group_end and later[2] == "skip":
                    group_end = later[1]
            chars.extend((ch, hole_start, group_end, True) for ch in f"[^{key}]")
        elif mode == "gap":
            chars.append((" ", hole_start, hole_end, False))
        index = hole_end

    def assemble(keep_markers: bool) -> tuple[str, list[int], list[int]]:
        out: list[str] = []
        starts: list[int] = []
        ends: list[int] = []
        for ch, ch_start, ch_end, marker in chars:
            if marker and not keep_markers:
                continue
            if ch.isspace():
                if out and out[-1] == " ":
                    ends[-1] = max(ends[-1], ch_end)
                    continue
                ch = " "
            out.append(ch)
            starts.append(ch_start)
            ends.append(ch_end)
        while out and out[-1] == " ":
            out.pop(), starts.pop(), ends.pop()
        lead = 0
        while lead < len(out) and out[lead] == " ":
            lead += 1
        return "".join(out[lead:]), starts[lead:], ends[lead:]

    view, starts, ends = assemble(True)
    plain, plain_starts, plain_ends = assemble(False)
    if not view:
        return None
    return (starts[0], ends[-1], view, tuple(starts), tuple(ends), plain, tuple(plain_starts), tuple(plain_ends))
