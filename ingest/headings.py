"""Stored designators and headings without the footnotes set in them (ADR-0113).

A section version's `num` and `heading` are written when its text first arrives
and never again (ADR-0007), so a change to how the parser reads them reaches no
stored row. `python -m ingest headings` reads them again:

- **sections**, from the stored XML. Only a version whose XML has the word
  `footnote` before the end of its first heading can differ, and that is asked
  of the first `XML_PREFIX` characters of each row, so the scan never reads a
  whole fragment it will not parse.
- **the levels above**, from each title's newest loaded file, because
  `structure_nodes` keeps no XML. A title whose file is not on disk is reported
  and left as it is; its nodes are written again at the title's next load.

A row is written only when what the parser reads now differs from what is
stored, so a second run changes nothing. The search documents of the changed
rows get their new `num` and `heading`, and the changed sections' version-change
rows are computed again, since `heading_changed` compares the stored headings.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator

from lxml import etree
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from db.models import (
    ReleasePoint,
    Section,
    SectionVersion,
    SectionVersionChange,
    StructureNode,
    Title,
    TitleVersion,
)
from ingest import search_sync, version_changes
from ingest.download import DOWNLOAD_DIR, zip_target
from ingest.load import SECTIONS_METHOD
from ingest.load_all import _extracted, _file_form
from ingest.parser import parser_for, parser_for_namespace

XML_PREFIX = 2000
"""Characters of each fragment the scan reads. A section's start tag, its
designator and its heading end inside it: over the 5,142 versions of Titles 16
and 27 the first heading ends at character 376 at the median and 877 at the
latest. A row whose heading ends later is parsed in full."""

SCAN_WINDOW = 20_000
"""Version ids per scan statement."""

PARSE_BATCH = 100
"""Fragments parsed per round trip (gotcha 6: one can be hundreds of KB)."""

OnEvent = Callable[[str], None] | None


@dataclass
class Change:
    identifier: str
    field: str
    before: str | None
    after: str | None


@dataclass
class HeadingStats:
    versions_scanned: int = 0
    versions_parsed: int = 0
    versions_changed: int = 0
    sections_changed: int = 0
    titles_read: int = 0
    titles_without_file: list[str] = field(default_factory=list)
    nodes_changed: int = 0
    changes: list[Change] = field(default_factory=list)

    @property
    def changed(self) -> int:
        return self.versions_changed + self.nodes_changed


# ------------------------------------------------------------------ sections


def candidate_versions(session: Session) -> Iterator[list[int]]:
    """Ids of the versions whose designator or heading can hold a footnote, a
    window of ids at a time.

    Both generations name a footnote in the markup of its reference mark
    (`class="footnoteRef"`) and of its body (`type="footnote"`, `<footnote>`),
    and a section's designator and heading are the first things in its
    fragment. So one is inside them only when `footnote` comes before the
    first `/heading>`; a prefix with no `/heading>` at all decides nothing and
    the row is parsed.
    """
    low, high = session.execute(
        select(func.min(SectionVersion.id), func.max(SectionVersion.id))
    ).one()
    if low is None:
        return
    head = func.left(SectionVersion.xml, XML_PREFIX)
    mark = func.strpos(head, "footnote")
    close = func.strpos(head, "/heading>")
    start = low
    while start <= high:
        stop = start + SCAN_WINDOW
        yield list(
            session.scalars(
                select(SectionVersion.id)
                .where(
                    SectionVersion.id >= start,
                    SectionVersion.id < stop,
                    or_(close == 0, and_(mark > 0, mark < close)),
                )
                .order_by(SectionVersion.id)
            )
        )
        start = stop


def fix_versions(
    session: Session,
    version_ids: Iterable[int],
    stats: HeadingStats,
    *,
    dry_run: bool = False,
) -> tuple[list[dict[str, object]], set[int]]:
    """Read `num` and `heading` again for these versions and write the ones
    that differ. Flushes, never commits. Returns the search updates for the
    rows it changed and the sections they belong to."""
    ids = list(version_ids)
    documents: list[dict[str, object]] = []
    sections: set[int] = set()
    for offset in range(0, len(ids), PARSE_BATCH):
        rows = session.execute(
            select(
                SectionVersion.id,
                SectionVersion.section_id,
                SectionVersion.first_release_id,
                SectionVersion.num,
                SectionVersion.heading,
                SectionVersion.xml,
                Section.identifier,
            )
            .join(Section, Section.id == SectionVersion.section_id)
            .where(SectionVersion.id.in_(ids[offset : offset + PARSE_BATCH]))
            .order_by(SectionVersion.id)
        ).all()
        for row in rows:
            stats.versions_parsed += 1
            root = etree.fromstring(row.xml.encode("utf-8"))
            num, heading = parser_for_namespace(etree.QName(root).namespace).labels(root)
            if (num, heading) == (row.num, row.heading):
                continue
            stats.versions_changed += 1
            sections.add(row.section_id)
            if num != row.num:
                stats.changes.append(Change(row.identifier, "num", row.num, num))
            if heading != row.heading:
                stats.changes.append(Change(row.identifier, "heading", row.heading, heading))
            documents.append(
                {
                    "identifier": row.identifier,
                    "first_release_id": row.first_release_id,
                    "num": num,
                    "heading": heading,
                }
            )
            if not dry_run:
                session.execute(
                    update(SectionVersion)
                    .where(SectionVersion.id == row.id)
                    .values(num=num, heading=heading)
                )
    if not dry_run:
        session.flush()
    return documents, sections


# ----------------------------------------------------------- structure nodes


@dataclass(frozen=True)
class FileLoad:
    """A title and the newest release point its file was loaded at."""

    title_id: int
    title_num: str
    release_id: int
    release_label: str


def newest_file_loads(session: Session) -> list[FileLoad]:
    """Each title with the newest release point its file was loaded at. A load
    assembled from the classification tables (ADR-0095) read no title file."""
    rows = session.execute(
        select(Title.id, Title.num, ReleasePoint.id, ReleasePoint.label)
        .select_from(TitleVersion)
        .join(Title, Title.id == TitleVersion.title_id)
        .join(ReleasePoint, ReleasePoint.id == TitleVersion.release_id)
        .where(
            TitleVersion.sections_loaded.is_not(None),
            TitleVersion.load_method != SECTIONS_METHOD,
        )
        .order_by(Title.id, ReleasePoint.seq.desc())
    ).all()
    newest: dict[int, FileLoad] = {}
    for title_id, title_num, release_id, release_label in rows:
        newest.setdefault(title_id, FileLoad(title_id, title_num, release_id, release_label))
    return list(newest.values())


def fix_structure(
    session: Session,
    load: FileLoad,
    xml_path: Path,
    stats: HeadingStats,
    *,
    dry_run: bool = False,
) -> list[dict[str, object]]:
    """Read the designators and headings of one title's hierarchy again from
    its file at `load`'s release point, and write the ones that differ.

    Only a node this release describes: `_load_structure` gives a node the view
    of the newest release point that holds it, so a node last seen at an older
    one keeps what that load wrote.
    """
    nodes = {
        node.identifier: node
        for node in session.scalars(
            select(StructureNode).where(
                StructureNode.title_id == load.title_id,
                StructureNode.last_release_id == load.release_id,
            )
        )
    }
    documents: list[dict[str, object]] = []
    for record in parser_for(xml_path).iter_structure(xml_path):
        node = nodes.get(record.identifier)
        if node is None or (node.num, node.heading) == (record.num, record.heading):
            continue
        stats.nodes_changed += 1
        if node.num != record.num:
            stats.changes.append(Change(node.identifier, "num", node.num, record.num))
        if node.heading != record.heading:
            stats.changes.append(
                Change(node.identifier, "heading", node.heading, record.heading)
            )
        documents.append({"identifier": node.identifier, "heading": record.heading})
        if not dry_run:
            node.num = record.num
            node.heading = record.heading
    if not dry_run:
        session.flush()
    return documents


# ------------------------------------------------------------------- the run


def run(
    session: Session,
    *,
    dry_run: bool = False,
    structure: bool = True,
    releases_dir: Path = DOWNLOAD_DIR,
    on_event: OnEvent = None,
) -> HeadingStats:
    """The whole pass over one session, committed a batch at a time."""
    say = on_event or (lambda _line: None)
    stats = HeadingStats()
    changed_sections: set[int] = set()

    for window in candidate_versions(session):
        if not window:
            continue
        documents, sections = fix_versions(session, window, stats, dry_run=dry_run)
        changed_sections |= sections
        if not dry_run:
            session.commit()
            search_sync.update_section_labels(documents)
        session.expunge_all()
    stats.versions_scanned = session.scalar(select(func.count(SectionVersion.id))) or 0
    stats.sections_changed = len(changed_sections)
    say(
        f"sections: {stats.versions_scanned} versions, {stats.versions_parsed} parsed, "
        f"{stats.versions_changed} changed in {stats.sections_changed} sections"
    )

    if changed_sections and not dry_run:
        with_rows = set(
            session.scalars(
                select(SectionVersionChange.section_id)
                .where(SectionVersionChange.section_id.in_(changed_sections))
                .distinct()
            )
        )
        if with_rows:
            version_changes.compute_in_batches(session, sorted(with_rows))
            say(f"version-change rows computed again for {len(with_rows)} sections")

    if structure:
        for load in newest_file_loads(session):
            zip_path = zip_target(
                load.release_label, _file_form(load.title_num), dest_dir=releases_dir
            )
            if not zip_path.exists():
                stats.titles_without_file.append(f"{load.title_num}@{load.release_label}")
                continue
            with _extracted(zip_path) as xml_path:
                documents = fix_structure(session, load, xml_path, stats, dry_run=dry_run)
            stats.titles_read += 1
            if not dry_run:
                session.commit()
                search_sync.update_structure_labels(documents)
            session.expunge_all()
        say(
            f"levels above the section: {stats.titles_read} titles read, "
            f"{stats.nodes_changed} nodes changed"
        )
        if stats.titles_without_file:
            say(
                "no file on disk, left as stored: "
                + ", ".join(stats.titles_without_file)
            )
    return stats


def print_changes(stats: HeadingStats, *, limit: int | None = None) -> None:
    shown = stats.changes if limit is None else stats.changes[:limit]
    for change in shown:
        print(f"{change.identifier} {change.field}")
        print(f"  - {change.before}")
        print(f"  + {change.after}")
    if len(shown) < len(stats.changes):
        print(f"… and {len(stats.changes) - len(shown)} more", file=sys.stderr)
