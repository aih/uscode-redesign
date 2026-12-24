"""A long section asked in parts (ADR-0132).

A set's descriptor may give `parts`, the most words of text one request holds.
A section with more text is cut at its provisions into parts. Each part is a
packet of its own: `attribute.render` writes the part's segments, the note
paragraphs that may bear on them and the statute text those paragraphs cite,
and the part is asked, checked, returned and reviewed as a section is. `join`
makes one answer of the parts' answers, and the section's layer is built from
that answer.

A paragraph of an Amendments note is left out of a part only where its
opening words name provisions of other parts alone (`Subsec. (b)(2). Pub. L.
…`). Provisions that a paragraph of the note redesignates are counted as one
provision under either designation, a paragraph without such an opening is
given with the paragraph before it, and one that opens a year without naming
a provision is given to every part.
"""

from __future__ import annotations

import math
import re
from dataclasses import replace
from typing import Any

from provenance.collect import Packet, Part, Reading, _section_tail, law_of
from provenance.packet import SectionText, Segment

#: The words that name a level of a section in a note, outermost first.
LEVELS = ("subsec", "par", "subpar", "cl", "subcl")

_YEAR = re.compile(r"(\d{4})—")
_OPENS = re.compile(r"(Subsecs?|Pars?|Subpars?|Cls?|Subcls?)\.\s+")
_GROUP = re.compile(r"(?:\([0-9A-Za-z]{1,8}\))+")
_JOINS = re.compile(r"(,\s+and\s+|,\s+|\s+and\s+|\s+to\s+|\s+through\s+)")
_MOVED = re.compile(r"redesignat|renumber|relett|transferr", re.IGNORECASE)
_WHOLE = re.compile(r"amended section|section catchline|section heading|entire section")
_REFERRED = re.compile(r"referred to in (subsecs?|pars?)\.\s+", re.IGNORECASE)
_ROMAN = frozenset("ivx")
_ELSEWHERE = re.compile(r"\s+of\s+(?:section|sections|act|Pub\.|title)\b(?!\s+as\b)")

Named = tuple[str, str | None]
"""A provision as a note's opening words name it: its designator at the
section's first level and, where the words go further, at the second."""


def words(packet: Packet | Reading) -> int:
    """The words of a section's text, as a request shows it."""
    return sum(len(segment.view.split()) for segment in packet.section.segments)


def label(packet: Packet) -> str:
    """What a report and a descriptor's `findings` call a packet."""
    part = packet.part
    return packet.citation if part is None else f"{packet.citation}, part {part.number}"


def split(packet: Packet, limit: int | None) -> list[Packet]:
    """The packets a section is asked as: the section itself where its text is
    at most `limit` words, and its parts otherwise, in order."""
    if not limit or packet.part is not None or words(packet) <= limit:
        return [packet]
    section = packet.section
    runs = _pack(_pieces(section, limit), limit)
    if len(runs) < 2:
        return [packet]
    tree = _Tree(section)
    notes = _Notes(packet, tree)
    parts: list[Packet] = []
    for number, run in enumerate(runs, 1):
        keys = frozenset(segment.key for segment in run)
        whole = {block for block, held in tree.under.items() if held and all(s.key in keys for s in held)}
        around: set[str] = set()
        for segment in run:
            block: str | None = segment.block
            while block is not None and block not in around:
                around.add(block)
                block = tree.parents.get(block)
        left_out, years = notes.for_part(keys, whole)
        parts.append(
            replace(
                packet,
                part=Part(
                    number=number,
                    of=len(runs),
                    segments=keys,
                    provisions=frozenset(whole | around),
                    says=_says(section, tree, run, whole, around, number),
                    left_out=left_out,
                    years=years,
                    texts_left_out=notes.texts_left_out(left_out),
                ),
            )
        )
    return parts


class _Tree:
    """A section's provisions: each one's parent, its children, and the
    segments it and the provisions inside it hold."""

    def __init__(self, section: SectionText) -> None:
        self.root = section.identifier
        self.parents: dict[str, str | None] = {block.key: block.parent for block in section.blocks}
        self.parents.setdefault(self.root, None)
        self.children: dict[str, list[str]] = {}
        for block in section.blocks:
            if block.parent is not None:
                self.children.setdefault(block.parent, []).append(block.key)
        self.under: dict[str, list[Segment]] = {key: [] for key in self.parents}
        for segment in section.segments:
            block: str | None = segment.block
            while block is not None:
                self.under.setdefault(block, []).append(segment)
                block = self.parents.get(block)
        #: A provision that stands out of its fellows' series, by the fellow
        #: before it: the Code's file has clauses (ii) and (iii) of 42 U.S.C.
        #: 405(j)(6)(C) as provisions of the section, after subsection (j).
        self.with_: dict[str, str] = {}
        for fellows in self.children.values():
            ordinals = [_ordinal(designator(key)) for key in fellows]
            series = _rising(ordinals)
            before: str | None = None
            for at, key in enumerate(fellows):
                if at in series:
                    before = key
                elif before is not None:
                    self.with_[key] = before

    def child_holding(self, block: str, inner: str) -> str | None:
        """The child of `block` that is `inner` or contains it, or `None`
        where `inner` is `block` itself."""
        found: str | None = None
        at: str | None = inner
        while at is not None and at != block:
            found, at = at, self.parents.get(at)
        return found if at == block else None


def designator(key: str) -> str:
    """`5` for `/us/usc/t42/s1395ww/d/5`, and for its second provision `…/5~2`."""
    return key.rsplit("/", 1)[-1].split("~")[0]


def _rising(ordinals: list[int | None]) -> set[int]:
    """The places of the longest rising run of `ordinals`, which is the
    series a provision's fellows stand in: `a` to `j` and `k` to `u` of `a` …
    `j`, `ii`, `iii`, `k` … `u`."""
    best: list[tuple[int, int]] = []  # (length, the place before) for the run that ends at each place
    for at, value in enumerate(ordinals):
        length, before = (1, -1) if value is not None else (0, -1)
        for earlier in range(at):
            other = ordinals[earlier]
            if value is not None and other is not None and other < value and best[earlier][0] + 1 > length:
                length, before = best[earlier][0] + 1, earlier
        best.append((length, before))
    if not best:
        return set()
    at = max(range(len(best)), key=lambda place: (best[place][0], -place))
    found: set[int] = set()
    while at >= 0 and best[at][0] > 0:
        found.add(at)
        at = best[at][1]
    return found


def _size(segments: list[Segment]) -> int:
    return sum(len(segment.view.split()) for segment in segments)


def _pieces(section: SectionText, limit: int) -> list[list[Segment]]:
    """The section's segments in runs that a part does not divide: a provision
    of at most `limit` words whole, and a longer one as the runs of the
    provisions inside it. The words of a divided provision that stand outside
    the provisions it contains go with the provision after them, and at its
    end with the provision before them."""
    tree = _Tree(section)

    def cut(block: str) -> list[list[Segment]]:
        mine = tree.under[block]
        if _size(mine) <= limit or not tree.children.get(block):
            return [mine]
        pieces: list[list[Segment]] = []
        lead: list[Segment] = []
        done: set[str] = set()
        at = 0
        while at < len(mine):
            segment = mine[at]
            child = tree.child_holding(block, segment.block)
            if child is None:
                # The provision's own words: before its first inner provision,
                # between two of them or after the last.
                (pieces[-1] if pieces else lead).append(segment)
                at += 1
                continue
            inner = tree.under[child]
            if child in done or mine[at : at + len(inner)] != inner:
                return [mine]  # the provision's segments do not stand together: it is not divided
            done.add(child)
            if child in tree.with_ and pieces:
                pieces[-1] += inner  # out of its series: with the provision before it
                at += len(inner)
                continue
            cuts = cut(child)
            cuts[0] = lead + cuts[0]
            lead = []
            pieces += cuts
            at += len(inner)
        return pieces if pieces else [mine]

    return cut(section.identifier)


def _pack(pieces: list[list[Segment]], limit: int) -> list[list[Segment]]:
    """Runs of pieces of at most `limit` words, near one size: as few runs as
    hold the words, each piece in the run its middle falls in. A piece longer
    than `limit` is a run of its own."""
    total = sum(_size(piece) for piece in pieces)
    count = max(1, math.ceil(total / limit))
    target = total / count
    runs: list[list[Segment]] = [[]]
    held = passed = 0
    for piece in pieces:
        size = _size(piece)
        falls_in = min(count - 1, int((passed + size / 2) / target))
        if runs[-1] and (falls_in > len(runs) - 1 or held + size > limit):
            runs.append([])
            held = 0
        runs[-1].extend(piece)
        held += size
        passed += size
    return runs


def _listed(names: list[str]) -> str:
    quoted = [f"`{name}`" for name in names]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " and " + quoted[-1]


def _says(section: SectionText, tree: _Tree, run: list[Segment], whole: set[str], around: set[str], number: int) -> str:
    outer = [
        block.key
        for block in section.blocks
        if block.key in whole and tree.parents.get(block.key) not in whole and block.key != tree.root
    ]
    divided = [block.key for block in section.blocks if block.key in around - whole and block.key != tree.root]
    own = [key for key in divided if any(segment.block == key for segment in run)]
    holds = f"the provisions {_listed([section.short(key) for key in outer])}" if len(outer) > 1 else (
        f"the provision {_listed([section.short(key) for key in outer])}" if outer else "words of the section"
    )
    if own:
        holds += f", with the words of {_listed([section.short(key) for key in own])} that stand outside the provisions inside"
    containing = (
        f" a base for each provision that contains the part ({_listed([section.short(key) for key in divided])}) "
        "where its base differs from its container's,"
        if divided
        else ""
    )
    return (
        f"This section is attributed in parts, and this request is for part {number}: {holds}. "
        "TEXT holds this part's segments alone, under the ids they have in the whole section. The attribution "
        "of the part covers these segments alone: its marks, noted errors and differences name no other "
        "segment, and it shows no change to a provision of another part. Its bases are the base of the section "
        f"(`.`), a base for `H*`,{containing} and a base for each provision of the part whose base differs from "
        "its container's. NOTES leaves out the paragraphs of the Amendments note that name provisions of other "
        "parts alone, and STATUTE TEXT leaves out the provisions that only those paragraphs cite. A paragraph "
        "keeps the id it has in the whole note. Where the paragraph that opens a year is left out, the year "
        "stands in square brackets before the next paragraph given."
    )


# ----------------------------------------------------------------- the notes


def _kind(token: str) -> str | None:
    """`digit`, `upper`, `letter`, or `roman` for a lower-case designator that
    can be a clause's as well as a subsection's (`i`, `v`, `x`, `ii`)."""
    if re.fullmatch(r"\d+[A-Za-z]?(?:[–-]\d+)?", token):
        return "digit"
    if token.isalpha() and token.isupper():
        return "upper"
    if token.isalpha() and token.islower():
        return "roman" if set(token) <= _ROMAN else "letter"
    return None


def _ordinal(token: str) -> int | None:
    """Where a designator stands among its fellows: 3 for `3` and for `c`, 28
    for `bb`."""
    if token.isdigit():
        return int(token)
    if token.isalpha() and token.islower() and len(set(token)) == 1:
        return (len(token) - 1) * 26 + ord(token[0]) - ord("a") + 1
    return None


def _between(first: str, last: str) -> list[str] | None:
    """The designators from `first` to `last`, or `None` where the two do not
    stand in one series."""
    low, high = _ordinal(first), _ordinal(last)
    if low is None or high is None or first.isdigit() != last.isdigit() or not low <= high <= low + 200:
        return None
    if first.isdigit():
        return [str(n) for n in range(low, high + 1)]
    return [chr(ord("a") + (n - 1) % 26) * ((n - 1) // 26 + 1) for n in range(low, high + 1)]


def _groups(text: str, at: int = 0) -> tuple[list[tuple[list[str], str | None]], int] | None:
    """The designators that stand at `at`, as (the designators of one
    provision, the word that joins it to the one before: `and` or `to`), and
    where they end. `None` where no designator stands there."""
    items: list[tuple[list[str], str | None]] = []
    joined: str | None = None
    while True:
        group = _GROUP.match(text, at)
        if group is None:
            return (items, at) if items and joined is None else None
        items.append((re.findall(r"\(([^()]+)\)", group.group(0)), joined))
        at = group.end()
        joins = _JOINS.match(text, at)
        if joins is None:
            return items, at
        after = _GROUP.match(text, joins.end())
        if after is None:
            return items, at
        joined = "to" if joins.group(1).strip() in ("to", "through") else "and"
        at = joins.end()


def named(text: str, first: str = "subsec") -> list[Named] | None:
    """The provisions a note paragraph's opening words name, each by its
    designators at the section's first two levels. `first` is the word for the
    section's first level. `None` where the paragraph has no such opening, or
    one that cannot be read.

    `Subsec. (e)(2)(C), (D)(i).` names `e`, `2`. `Subsecs. (a), (c)(1) to (3).`
    names `a`; `c`, `1`; `c`, `2`; `c`, `3`. A lower-case designator that can
    be a clause's and a subsection's (`(ii)` after `Subsecs. (b)(1)(A)(i),`)
    is read as both."""
    year = _YEAR.match(text)
    rest = text[year.end() :] if year else text
    opens = _OPENS.match(rest)
    if opens is None or opens.group(1).lower().rstrip("s") != first:
        return None
    read = _groups(rest, opens.end())
    if read is None:
        return None
    items, end = read
    if not (rest.startswith(". ", end) or rest[end:] == "."):
        return None
    return _names(items, opens.group(1).endswith("s"), first)


def referred(text: str, first: str = "subsec") -> list[Named] | None:
    """The provisions a References in Text paragraph says its words are in
    (`…, referred to in subsecs. (b)(1) and (c), is …`), or `None` where it
    names none that can be read."""
    found: list[Named] = []
    mentions = list(_REFERRED.finditer(text))
    for mention in mentions:
        read = _groups(text, mention.end())
        names = _names(read[0], mention.group(1).endswith("s"), first) if read and mention.group(1).lower().rstrip("s") == first else None
        if names is None:
            return None
        found += names
    return found or None


def _names(items: list[tuple[list[str], str | None]], several: bool, first: str) -> list[Named] | None:
    """The provisions a run of designators names, each by its first two
    levels. `several` says the run follows a plural (`Subsecs.`), so that a
    designator after the first can be another subsection's."""
    # The kinds of designator at the first two levels: a letter then a number
    # in a section of subsections, a number then a capital in one of paragraphs.
    lettered = first == "subsec"
    found: list[Named] = []
    top: str | None = None
    second: str | None = None
    depth = 0
    for tokens, joined in items:
        kind = _kind(tokens[0])
        before = (top, second)
        if top is None:
            if kind not in (("letter", "roman") if lettered else ("digit",)):
                return None
            level = 0
        elif lettered and kind == "letter":
            level = 0
        elif lettered and kind == "roman":
            if len(tokens) > 1 and _kind(tokens[1]) == "digit":
                level = 0  # `(i)(2)`: a subsection and its paragraph
            elif several and depth >= 3:
                return None  # a clause of the provision before, or another subsection
            else:
                level = 0 if several else 2
        elif not lettered and kind == "digit":
            level = 0
        elif lettered and kind == "digit":
            level = 1
        elif not lettered and kind == "upper":
            if depth >= 3 and set(tokens[0]) <= set("IVXLCDM"):
                return None  # a subclause of the provision before, or another subparagraph
            level = 1
        else:
            level = 2  # a deeper designator leaves the first two levels as they were
        if level == 0:
            top, second, depth = tokens[0], (tokens[1] if len(tokens) > 1 else None), len(tokens)
        elif level == 1:
            second, depth = tokens[0], 1 + len(tokens)
        else:
            depth = max(depth, 3)
        assert top is not None
        if joined == "to" and level == 0 and before[0] != top:
            tops = _between(before[0] or "", top)
            if tops is None:
                return None
            found += [(name, None) for name in tops]
        elif joined == "to" and level == 1 and before[1] is not None and second is not None:
            seconds = _between(before[1], second)
            found += [(top, None)] if seconds is None else [(top, name) for name in seconds]
        else:
            found.append((top, second))
    return list(dict.fromkeys(found))


class _Classes:
    """Designators that a note says were one provision under another
    designation, as classes."""

    def __init__(self) -> None:
        self._parent: dict[Any, Any] = {}

    def find(self, item: Any) -> Any:
        self._parent.setdefault(item, item)
        while self._parent[item] != item:
            self._parent[item] = self._parent[self._parent[item]]
            item = self._parent[item]
        return item

    def union(self, items: list[Any]) -> None:
        for other in items[1:]:
            self._parent[self.find(other)] = self.find(items[0])


def _mentioned(text: str, word: str, kinds: tuple[str, ...]) -> list[str]:
    """The designators that follow `word` (`subsec.`, `subsecs.`) in the
    clauses of a paragraph that say a provision was redesignated, each the
    first of its provision's, with the ones a range covers: `g`, `h`, `i` for
    `redesignated subsecs. (g) to (i) as …`."""
    found: list[str] = []
    for clause in re.split(r";|\.\s", re.sub(rf"\b((?:sub)?(?:{'|'.join(LEVELS)})s?)\.\s", r"\1.~", text, flags=re.IGNORECASE)):
        if not _MOVED.search(clause):
            continue
        for mention in re.finditer(rf"\b{word}s?\.~", clause, re.IGNORECASE):
            stretch = re.split(rf"\b(?:{'|'.join(LEVELS)})s?\.~", clause[mention.end() :], maxsplit=1, flags=re.IGNORECASE)[0]
            last: str | None = None
            end = 0
            here: list[str] = []
            for group in _GROUP.finditer(stretch):
                token = re.findall(r"\(([^()]+)\)", group.group(0))[0]
                ranged = re.fullmatch(r"\s+(?:to|through)\s+", stretch[end : group.start()]) is not None
                end = group.end()
                if stretch[: group.start()][-1:].isalnum():
                    last = None  # `section 5105(c)(2)`: a provision of an Act
                    continue
                if _kind(token) not in kinds:
                    last = None
                    continue
                if _ELSEWHERE.match(stretch, end):
                    last = None  # `as subsec. (j) of section 1395f of this title`: of another section
                    continue
                if ranged and last is not None:
                    here += _between(last, token) or []
                here.append(token)
                last = token
            found += here
    return found


class _Notes:
    """Which paragraphs of a section's notes, and which statute texts, a part
    of the section is given."""

    def __init__(self, packet: Packet, tree: _Tree) -> None:
        self.packet = packet
        self.tree = tree
        tops = tree.children.get(tree.root, [])
        numbered = bool(tops) and all(_kind(designator(key)) == "digit" for key in tops)
        self.first = "par" if numbered else "subsec"
        level = LEVELS.index(self.first)
        top_kinds = ("digit",) if numbered else ("letter", "roman")
        second_kinds = ("upper",) if numbered else ("digit",)
        #: (the paragraph's id, the year it falls under, whether it opens the
        #: year, the provisions it names or `None` for every provision)
        self.paragraphs: list[tuple[str, str | None, bool, list[Named] | None]] = []
        #: The same for the paragraphs of a References in Text note.
        self.references: list[tuple[str, list[Named] | None]] = [
            (f"{note.key}.{number}", referred(text, self.first))
            for note in packet.notes
            if note.topic == "referencesInText" and note.full
            for number, text in enumerate(note.paragraphs, 1)
        ]
        self.tops = _Classes()
        self.seconds = _Classes()
        moved: list[tuple[str, list[Named] | None]] = []
        for note in packet.notes:
            if note.topic != "amendments" or not note.full:
                continue
            year: str | None = None
            before: list[Named] | None = None
            for number, text in enumerate(note.paragraphs, 1):
                opens = _YEAR.match(text)
                if opens:
                    year = opens.group(1)
                scope = named(text, self.first)
                if scope is None and not opens and not _OPENS.match(text) and not _WHOLE.search(text):
                    scope = before  # a further paragraph on the provision before
                before = scope
                self.paragraphs.append((f"{note.key}.{number}", year, bool(opens), scope))
                if _MOVED.search(text):
                    moved.append((text, scope))
        for text, scope in moved:
            # The subsections a paragraph says were redesignated are one
            # class with the ones its opening words name, and so are the
            # paragraphs it says were redesignated under one subsection.
            outer = _mentioned(text, LEVELS[level], top_kinds)
            if outer:
                self.tops.union([top for top, _ in scope or []] + outer)
            inner = _mentioned(text, LEVELS[level + 1], second_kinds)
            if inner:
                inner += [second for _, second in scope or [] if second]
                for top in {top for top, _ in scope or []}:
                    self.seconds.union([(self.tops.find(top), second) for second in inner])
        # A class of subsections is one provision for the paragraphs under it.
        merged: dict[Any, list[Any]] = {}
        for item in list(self.seconds._parent):
            under = (self.tops.find(item[0]), item[1])
            merged.setdefault(under, [under]).append(item)
        for items in merged.values():
            self.seconds.union(items)
        self.now = {self.tops.find(designator(key)) for key in tops if key not in tree.with_}
        self.now_second = {
            self._second(designator(key), designator(child))
            for key in tops
            for child in tree.children.get(key, [])
            if key not in tree.with_ and child not in tree.with_
        }

    def _second(self, top: str, second: str) -> Any:
        return self.seconds.find((self.tops.find(top), second))

    def for_part(self, keys: frozenset[str], whole: set[str]) -> tuple[frozenset[str], tuple[tuple[str, str], ...]]:
        """(the paragraphs a part is not given, the year to print before a
        paragraph whose year's first paragraph it is not given)."""
        tree = self.tree
        full: set[Any] = set()
        partly: set[Any] = set()
        seconds: set[Any] = set()
        for key in tree.children.get(tree.root, []):
            held = [segment for segment in tree.under[key] if segment.key in keys]
            if not held:
                continue
            # A provision out of its series is read as words of the one before it.
            top = self.tops.find(designator(tree.with_.get(key, key)))
            if key in whole or key in tree.with_:
                full.add(top)
                continue
            partly.add(top)
            for child in tree.children.get(key, []):
                if any(segment.key in keys for segment in tree.under[child]):
                    seconds.add(self._second(designator(key), designator(tree.with_.get(child, child))))

        def bears(scope: list[Named] | None) -> bool:
            if scope is None:
                return True
            for top, second in scope:
                root = self.tops.find(top)
                if root not in self.now or root in full:
                    return True  # a provision the section no longer has, or one the part holds whole
                if root not in partly:
                    continue
                if second is None:
                    return True
                found = self._second(top, second)
                if found not in self.now_second or found in seconds:
                    return True
            return False

        left_out: set[str] = {key for key, scope in self.references if not bears(scope)}
        years: list[tuple[str, str]] = []
        shown: str | None = None
        for key, year, opens, scope in self.paragraphs:
            if not bears(scope):
                left_out.add(key)
                continue
            if not opens and year is not None and year != shown:
                years.append((key, year))
            shown = year
        return frozenset(left_out), tuple(years)

    def texts_left_out(self, left_out: frozenset[str]) -> frozenset[tuple[str, str]]:
        """The statute texts a part is not given: a provision that only
        paragraphs in `left_out` cite, and a provision whose narrower
        provisions, each with a text of its own, hold everything the other
        paragraphs cite in it. A text no paragraph cites, in its provision or
        in its section, is given to every part, and so is every text of the
        Act the credit names first."""
        cited: dict[str, list[tuple[str, str]]] = {}
        for note in self.packet.notes:
            if not note.full:
                continue
            for number, refs in enumerate(note.cites, 1):
                text = note.paragraphs[number - 1]
                after = 0
                for href, words_ in refs:
                    law = law_of(href)
                    if not law:
                        continue
                    tails = [_section_tail(href, law)]
                    at = text.find(words_, after)
                    if at >= 0:
                        after = at + len(words_)
                        if not tails[0]:
                            # `Pub. L. 89–97, §§ 307(a)(1), 308(b)(1),`: the
                            # reference names the law, and the words after it
                            # the sections.
                            tails = sections_after(text[after:]) or tails
                    if note.topic != "amendments" and not any(tails):
                        continue  # `this title`, with the law it is in: no provision of the law
                    cited.setdefault(law, []).extend((tail, f"{note.key}.{number}") for tail in tails)
        dropped: set[tuple[str, str]] = set()
        # The section's own Act, the first the credit names, is given to every part.
        own = next((source.id for source in self.packet.sources if source.kind == "law" and source.in_credit), None)
        for source in self.packet.sources:
            if source.kind != "law" or not source.href or source.id == own:
                continue
            tails = {
                text.href: _section_tail(text.href, source.href)
                for text in source.texts
                if text.kind != "none" and text.href
            }
            for href, tail in tails.items():
                citing = [(named, key) for named, key in cited.get(source.href, []) if _within(tail, named)]
                if not citing and tail:
                    # No paragraph cites the provision: the ones that cite its section.
                    section = tail.split("/")[1]
                    citing = [(named, key) for named, key in cited.get(source.href, []) if named.split("/")[1:2] == [section]]
                    if citing and all(key in left_out for _, key in citing):
                        dropped.add((source.id, href))
                    continue
                given = [named for named, key in citing if key not in left_out]
                narrower = [other for other in tails.values() if other.startswith(tail + "/")] if tail else []
                if citing and (
                    not given
                    or (narrower and all(any(named == other or named.startswith(other + "/") for other in narrower) for named in given))
                ):
                    dropped.add((source.id, href))
        return frozenset(dropped)


_SECTIONS = re.compile(r",?\s+§§?\s+")
_NUMBERED = re.compile(r"\s*(\d+[A-Za-z]?)((?:\([0-9A-Za-z]+\))*)")
_MORE = re.compile(r"\s*(?:\([0-9A-Za-z]+\))+")
_NEXT = re.compile(r",\s+and\s+|,\s+|\s+and\s+|\s+(?=\()")


def not_given(packet: Packet, answer: dict[str, Any]) -> list[str]:
    """The entries of a part's answer that rest on a note paragraph the
    part's request leaves out, as faults for `check-answer`. The paragraph is
    one of the section's, so the checks of step 3 take it."""
    part = packet.part
    if part is None:
        return []
    cited = [
        *((f"B{number}", base.get("note", "")) for number, base in enumerate(answer.get("bases", []), 1)),
        *((f"M{number}", mark.get("note", "")) for number, mark in enumerate(answer.get("marks", []), 1)),
        *((f"E{number}", error.get("ref", "")) for number, error in enumerate(answer.get("errors", []), 1)),
    ]
    return [
        f"{where}: {note} is a note paragraph this part's request does not give"
        for where, note in cited
        if isinstance(note, str) and note.strip() in part.left_out
    ]


def sections_after(text: str) -> list[str]:
    """The sections a citation lists after a law's name, each as its section
    and what the citation names below it: `/s307/a/1` and `/s308` for
    `, §§ 307(a)(1), 308(b) (2), (3), inserted …`. A section the citation
    names more than one provision of is the whole section. Empty where no
    list stands there or it cannot be read."""
    opens = _SECTIONS.match(text)
    if opens is None:
        return []
    at = opens.end()
    found: list[tuple[str, str, bool]] = []
    while True:
        numbered = _NUMBERED.match(text, at)
        more = None if numbered else _MORE.match(text, at)
        if numbered:
            found.append((numbered.group(1), numbered.group(2), False))
            at = numbered.end()
        elif more and found:
            found[-1] = (found[-1][0], found[-1][1], True)
            at = more.end()
        else:
            break
        if text[at : at + 1] in ("–", "-"):
            # `304(a)–(k)` is more of one section; `301–303` is a run of sections.
            if _NUMBERED.match(text, at + 1) and text[at + 1 : at + 2] != "(":
                return []
            found[-1] = (found[-1][0], found[-1][1], True)
            at += 1
            continue
        following = _NEXT.match(text, at)
        if following is None:
            break
        at = following.end()
    return [
        f"/s{number.lower()}" + ("" if more else "".join(f"/{name.lower()}" for name in re.findall(r"\(([^()]+)\)", below)))
        for number, below, more in found
    ]


def _within(one: str, other: str) -> bool:
    """Whether two provisions of a law, each as its section and what it names
    below (`/s308/g/8`), are one provision or one inside the other. A
    reference that names no section is the whole law."""
    return not one or not other or one == other or one.startswith(other + "/") or other.startswith(one + "/")


# ------------------------------------------------------------------ the join


def _given(section: SectionText, answer: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any] | None]:
    """An answer's bases: by provision, by heading, and the one for `H*`. A
    later base for the same place replaces an earlier one, as the check reads
    them."""
    blocks: dict[str, dict[str, Any]] = {}
    headings: dict[str, dict[str, Any]] = {}
    every: dict[str, Any] | None = None
    for base in answer.get("bases", []):
        at = (base.get("at") or "").strip()
        if at == "H*":
            every = base
        elif re.fullmatch(r"H\d+", at):
            headings[at] = base
        else:
            block = section.block_named(at)
            if block is not None:
                blocks[block.key] = base
    return blocks, headings, every


def _claim(base: dict[str, Any] | None) -> tuple[str, str, str] | None:
    if base is None:
        return None
    return ((base.get("source") or "").strip(), base.get("basis") or "", (base.get("note") or "").strip())


def join(section_packet: Packet, parts: list[Packet], answers: list[dict[str, Any]]) -> tuple[dict[str, Any], list[list[str]]]:
    """(one answer for the section, what each part's answer has to settle
    with the others).

    A provision in one part has the base that part gives it. A provision
    divided among parts, and the section, has the base of the first part that
    gives it one; where the parts' answers give it different sources, each of
    those parts has a finding that says what the others give. A heading keeps
    the source its own part gives it: `H*` is the one most headings have, and
    a heading it does not fit is named. Marks, noted errors and differences
    follow in the order of the parts."""
    section = section_packet.section
    tree = _Tree(section)
    given = [_given(section, answer) for answer in answers]
    held = [packet.part.segments for packet in parts]  # type: ignore[union-attr]
    findings: list[list[str]] = [[] for _ in parts]

    def base_of(blocks: dict[str, dict[str, Any]], block: str | None) -> tuple[dict[str, Any] | None, str | None]:
        while block is not None:
            if block in blocks:
                return blocks[block], block
            block = tree.parents.get(block)
        return None, None

    # The provisions more than one part holds words of, and the section.
    among: dict[str, list[int]] = {}
    for block in section.blocks:
        inside = [n for n, keys in enumerate(held) if any(s.key in keys for s in tree.under.get(block.key, []))]
        if len(inside) > 1 or block.key == tree.root:
            among[block.key] = inside or list(range(len(parts)))
    for block, inside in among.items():
        gives = {n: base_of(given[n][0], block) for n in inside}
        sources = {(base.get("source") or "").strip() if base else "" for base, _ in gives.values()}
        if len(sources) < 2:
            continue
        name = "the section (`.`)" if block == tree.root else f"the provision `{section.short(block)}`"
        said = []
        for n, (base, at) in gives.items():
            claim = _claim(base)
            if claim is None:
                said.append(f"part {n + 1} gives it no base")
                continue
            source, basis, note = claim
            rests = f"{basis} {note}".strip()
            through = "" if at == block else f", as the base of `{section.short(at or tree.root)}`"
            said.append(f"part {n + 1} gives {source} ({rests}{through})")
        finding = (
            f"the parts of the section are answered apart, and their answers give {name} different bases: "
            + "; ".join(said)
            + ". A provision has one base: give the one the credit and the notes support, and give a "
            "provision of this part a base of its own where that differs."
        )
        for n in inside:
            findings[n].append(finding)

    bases: list[dict[str, Any]] = []
    blocks: dict[str, dict[str, Any]] = {}
    for block in section.blocks:
        first = next((given[n][0][block.key] for n in range(len(parts)) if block.key in given[n][0]), None)
        if first is not None:
            blocks[block.key] = first
            bases.append({**first, "at": section.short(block.key)})

    # Headings: `H*` is the base most headings take from their own part.
    headings = [segment for segment in section.segments if segment.role == "heading"]
    part_of = {segment.key: n for n, keys in enumerate(held) for segment in headings if segment.key in keys}
    votes: dict[tuple[str, str, str], list[int]] = {}
    for n, (_, _, every) in enumerate(given):
        claim = _claim(every)
        if claim is not None:
            votes.setdefault(claim, []).append(n)
    star: dict[str, Any] | None = None
    if votes:
        most = max(votes, key=lambda claim: sum(1 for key, n in part_of.items() if n in votes[claim]))
        star = {**given[votes[most][0]][2], "at": "H*"}  # type: ignore[dict-item]
        bases.append(star)
    for segment in headings:
        n = part_of.get(segment.key)
        if n is None:
            continue
        own_blocks, own_headings, own_every = given[n]
        own = own_headings.get(segment.key) or own_every or base_of(own_blocks, segment.block)[0]
        whole = star or base_of(blocks, segment.block)[0]
        if own is not None and (segment.key in own_headings or _claim(own) != _claim(whole)):
            bases.append({**own, "at": segment.key})

    joined: dict[str, Any] = {"bases": bases, "marks": [], "errors": [], "differences": []}
    for answer in answers:
        for member in ("marks", "errors", "differences"):
            joined[member] += answer.get(member, [])
    return joined, findings

