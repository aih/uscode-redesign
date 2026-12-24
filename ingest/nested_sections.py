"""Stored sections cut at a section their text sets out, read again (ADR-0137).

Until ADR-0137 the loader took a `<section>` inside another section's text for
a section of the Code. It stored the inner element under the identifier the
source writes on it, and cleared it, with everything before it in its parent,
before the enclosing section was read. 25 U.S.C. 5329 sets out a model
agreement whose "SECTION 1." carries `/us/usc/t25/s1`: the agreement was
stored as a second text of 25 U.S.C. 1, and section 5329 as its source credit
and notes.

A section version is written when its text first arrives and never again
(ADR-0007), so the parser's reading reaches no stored row.
`python -m ingest nested-sections` reads the rows again:

- **the cut versions**, from the stored XML: a fragment that holds the emptied
  element (`emptied_section()`, asked of each parser);
- **each release point that maps one**, from the title's file under
  `data/releases`. The file's text of each cut section is stored and mapped,
  the cut version and the texts stored under the identifiers the section sets
  out are unmapped, and every section of the title takes the place in reading
  order the file gives it;
- **what no release point maps any more** is deleted, with its search
  documents, and the version-change rows of the sections are computed again.

A release point whose file is not on disk, or whose load was assembled from
the classification tables (ADR-0095) and read no file, is listed and left as
stored. A second run over a repaired database writes nothing.

A release point is committed when it is read. The deletions, the
version-change rows and the search documents are one step after the last of
them, committed together, and the cut versions are what a run finds its work
by: a run stopped before that commit leaves them, and the next run finishes.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Sequence

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from db.models import (
    ReleasePoint,
    Section,
    SectionReleaseMap,
    SectionUpdateItem,
    SectionVersion,
    SectionVersionChange,
    Title,
    TitleVersion,
)
from ingest import search_sync, version_changes
from ingest.download import DOWNLOAD_DIR, zip_target
from ingest.load import (
    GUID_BATCH_SIZE,
    SECTIONS_METHOD,
    VersionStore,
    _flush_guid_rows,
    _KnownVersion,
)
from ingest.load_all import _extracted, _file_form
from ingest.parser import PARSERS, parser_for, parser_for_fragment
from ingest.records import SectionRecord

SCAN_WINDOW = 20_000
"""Version ids per scan statement. The scan reads every stored fragment whole,
since the emptied element can stand anywhere in one."""

SCAN_BATCH = 5_000
"""Version ids per scan statement when the scan is of named titles."""

OnEvent = Callable[[str], None] | None


@dataclass
class NestedStats:
    versions_scanned: int = 0
    cut_versions: int = 0
    cut_sections: int = 0
    titles: list[str] = field(default_factory=list)
    releases_read: int = 0
    versions_written: int = 0
    mappings_removed: int = 0
    placements_written: int = 0
    versions_deleted: int = 0
    sections_deleted: int = 0
    left: list[str] = field(default_factory=list)
    """`{title}@{label} ({reason})` for each release point that maps a cut
    version and could not be read again."""


@dataclass(frozen=True)
class _Load:
    title_version_id: int
    release_id: int
    label: str
    seq: int
    method: str
    complete: bool


# ------------------------------------------------------------------- the scan


def cut_versions(
    session: Session, title_ids: Sequence[int] | None = None
) -> dict[int, dict[int, set[int]]]:
    """The stored versions that hold an emptied section, as
    title id → section id → version ids.

    With `title_ids` the scan reads the fragments of those titles alone: their
    version ids are listed first, without the XML, and the fragments are read
    by id.
    """
    markers = sorted({parser_class.emptied_section() for parser_class in PARSERS.values()})
    holds = or_(*(func.strpos(SectionVersion.xml, marker) > 0 for marker in markers))
    found: dict[int, dict[int, set[int]]] = {}

    def scan(*within) -> None:
        statement = (
            select(Section.title_id, Section.id, SectionVersion.id)
            .join(Section, Section.id == SectionVersion.section_id)
            .where(*within, holds)
        )
        for title_id, section_id, version_id in session.execute(statement):
            found.setdefault(title_id, {}).setdefault(section_id, set()).add(version_id)

    if title_ids is not None:
        if not title_ids:
            return found
        ids = sorted(
            session.scalars(
                select(SectionVersion.id)
                .join(Section, Section.id == SectionVersion.section_id)
                .where(Section.title_id.in_(sorted(title_ids)))
            )
        )
        for start in range(0, len(ids), SCAN_BATCH):
            scan(SectionVersion.id.in_(ids[start : start + SCAN_BATCH]))
        return found

    low, high = session.execute(
        select(func.min(SectionVersion.id), func.max(SectionVersion.id))
    ).one()
    if low is None:
        return found
    start = low
    while start <= high:
        stop = start + SCAN_WINDOW
        scan(SectionVersion.id >= start, SectionVersion.id < stop)
        start = stop
    return found


# --------------------------------------------------------------- one release


@dataclass
class _FileReading:
    """What one title file says, for the sections the pass needs."""

    sections: int
    placements: dict[tuple[str, bytes], tuple[int, str | None]]
    """(identifier, content hash) → (reading order, parent) for every section."""
    records: list[SectionRecord]
    """The records of the cut sections."""
    set_out: set[str]
    """The identifiers those records set out as sections of their own text."""


def _content_hash(record: SectionRecord) -> bytes:
    return hashlib.sha256(record.content_key.encode("utf-8")).digest()


def read_file(xml_path: Path, identifiers: set[str]) -> _FileReading:
    parser = parser_for(xml_path)
    placements: dict[tuple[str, bytes], tuple[int, str | None]] = {}
    records: list[SectionRecord] = []
    set_out: set[str] = set()
    sections = 0
    for record in parser.iter_sections(xml_path):
        sections += 1
        parent = record.ancestors[-1][1] if record.ancestors else None
        placements[(record.identifier, _content_hash(record))] = (record.seq, parent)
        if record.identifier in identifiers:
            records.append(record)
            set_out.update(parser.sections_set_out(record.xml))
    return _FileReading(sections, placements, records, set_out)


def _section_ids(session: Session, title_id: int, identifiers: set[str]) -> dict[str, int]:
    if not identifiers:
        return {}
    return {
        identifier: section_id
        for section_id, identifier in session.execute(
            select(Section.id, Section.identifier).where(
                Section.title_id == title_id, Section.identifier.in_(sorted(identifiers))
            )
        )
    }


def repair_release(
    session: Session,
    *,
    title_id: int,
    load: _Load,
    reading: _FileReading,
    cut_identifiers: set[str],
    known: dict[int, dict[bytes, _KnownVersion]],
    stats: NestedStats,
) -> set[int]:
    """Write one release point of one title as its file reads now. Flushes,
    never commits. Returns the sections it wrote to."""
    involved = _section_ids(session, title_id, cut_identifiers | reading.set_out)
    for section_id in involved.values():
        if section_id not in known:
            known[section_id] = {
                content_hash: _KnownVersion(version_id, first_release_id)
                for version_id, content_hash, first_release_id in session.execute(
                    select(
                        SectionVersion.id,
                        SectionVersion.content_hash,
                        SectionVersion.first_release_id,
                    ).where(SectionVersion.section_id == section_id)
                )
            }

    # The file's text of each cut section, as a load stores one.
    store = VersionStore(
        session,
        release_id=load.release_id,
        release_seq=load.seq,
        release_label=load.label,
        is_newest_for_title=False,
        existing_versions=known,
    )
    guid_rows: list[dict[str, object]] = []
    for record in reading.records:
        section_id = involved[record.identifier]
        parent = record.ancestors[-1][1] if record.ancestors else None
        version = store.store(
            record, section_id, parent_identifier=parent, seq_in_title=record.seq
        )
        placement = {"seq_in_title": record.seq, "parent_identifier": parent}
        session.execute(
            pg_insert(SectionReleaseMap)
            .values(section_version_id=version.id, release_id=load.release_id, **placement)
            .on_conflict_do_update(
                index_elements=["section_version_id", "release_id"], set_=placement
            )
        )
        for guid_ref in record.guid_refs:
            guid_rows.append(
                {
                    "guid": guid_ref.guid,
                    "release_id": load.release_id,
                    "identifier": guid_ref.identifier,
                }
            )
            if len(guid_rows) >= GUID_BATCH_SIZE:
                _flush_guid_rows(session, guid_rows)
                guid_rows.clear()
    if guid_rows:
        _flush_guid_rows(session, guid_rows)
    stats.versions_written += store.new_versions
    # The pass writes the search documents of these sections itself, once the
    # title is done, with the `is_current` each one ends with.
    store.versions_to_sync.clear()

    # Every mapped version of the title at this release point against the file.
    unmapped: set[int] = set()
    involved_ids = set(involved.values())
    rows = session.execute(
        select(
            SectionVersion.id,
            SectionVersion.section_id,
            SectionVersion.content_hash,
            Section.identifier,
            SectionReleaseMap.seq_in_title,
            SectionReleaseMap.parent_identifier,
        )
        .select_from(SectionReleaseMap)
        .join(SectionVersion, SectionVersion.id == SectionReleaseMap.section_version_id)
        .join(Section, Section.id == SectionVersion.section_id)
        .where(Section.title_id == title_id, SectionReleaseMap.release_id == load.release_id)
    ).all()
    for version_id, section_id, content_hash, identifier, seq, parent in rows:
        placed = reading.placements.get((identifier, bytes(content_hash)))
        if placed is None:
            if section_id in involved_ids:
                unmapped.add(version_id)
            continue
        if placed != (seq, parent):
            session.execute(
                update(SectionReleaseMap)
                .where(
                    SectionReleaseMap.section_version_id == version_id,
                    SectionReleaseMap.release_id == load.release_id,
                )
                .values(seq_in_title=placed[0], parent_identifier=placed[1])
            )
            stats.placements_written += 1
    if unmapped:
        session.execute(
            delete(SectionReleaseMap).where(
                SectionReleaseMap.release_id == load.release_id,
                SectionReleaseMap.section_version_id.in_(sorted(unmapped)),
            )
        )
        stats.mappings_removed += len(unmapped)
    if load.complete:
        session.execute(
            update(TitleVersion)
            .where(TitleVersion.id == load.title_version_id)
            .values(sections_loaded=reading.sections)
        )
    session.flush()
    return involved_ids


# ----------------------------------------------------------------- one title


def _loads(session: Session, title_id: int) -> list[_Load]:
    """Every load of the title, oldest release point first, so a text is
    stored at the earliest release point that carries it (ADR-0008)."""
    return [
        _Load(title_version_id, release_id, label, seq, method, loaded is not None)
        for title_version_id, release_id, label, seq, method, loaded in session.execute(
            select(
                TitleVersion.id,
                ReleasePoint.id,
                ReleasePoint.label,
                ReleasePoint.seq,
                TitleVersion.load_method,
                TitleVersion.sections_loaded,
            )
            .join(ReleasePoint, ReleasePoint.id == TitleVersion.release_id)
            .where(TitleVersion.title_id == title_id)
            .order_by(ReleasePoint.seq)
        )
    ]


def _mapped_at(session: Session, version_ids: set[int]) -> set[int]:
    if not version_ids:
        return set()
    return set(
        session.scalars(
            select(SectionReleaseMap.release_id)
            .where(SectionReleaseMap.section_version_id.in_(sorted(version_ids)))
            .distinct()
        )
    )


def _set_out_by(session: Session, title_id: int, sections: set[int]) -> set[int]:
    """The sections of the title whose identifiers the stored texts of
    `sections` set out. A cut text sets none out: its emptied element has no
    identifier."""
    identifiers: set[str] = set()
    for xml in session.scalars(
        select(SectionVersion.xml).where(SectionVersion.section_id.in_(sorted(sections)))
    ):
        identifiers.update(parser_for_fragment(xml).sections_set_out(xml))
    return set(_section_ids(session, title_id, identifiers).values())


def _versions_of(session: Session, sections: set[int]) -> set[int]:
    return set(
        session.scalars(
            select(SectionVersion.id).where(SectionVersion.section_id.in_(sorted(sections)))
        )
    )


def _delete_unmapped(
    session: Session, candidates: set[int], sections: set[int], stats: NestedStats
) -> list[tuple[str, int]]:
    """Delete the versions among `candidates` that no release point maps, and
    the sections among `sections` left with no version. Flushes, never
    commits. Returns the (identifier, first release) of each deleted version,
    which is the key of its search document."""
    if not candidates:
        return []
    still_mapped = set(
        session.scalars(
            select(SectionReleaseMap.section_version_id)
            .where(SectionReleaseMap.section_version_id.in_(sorted(candidates)))
            .distinct()
        )
    )
    gone = sorted(candidates - still_mapped)
    if not gone:
        return []
    keys = [
        (identifier, first_release_id)
        for identifier, first_release_id in session.execute(
            select(Section.identifier, SectionVersion.first_release_id)
            .join(Section, Section.id == SectionVersion.section_id)
            .where(SectionVersion.id.in_(gone))
        )
    ]
    session.execute(
        update(SectionUpdateItem)
        .where(SectionUpdateItem.section_version_id.in_(gone))
        .values(section_version_id=None)
    )
    session.execute(delete(SectionVersion).where(SectionVersion.id.in_(gone)))
    stats.versions_deleted += len(gone)

    empty = sorted(
        set(sections)
        - set(
            session.scalars(
                select(SectionVersion.section_id)
                .where(SectionVersion.section_id.in_(sorted(sections)))
                .distinct()
            )
        )
    )
    if empty:
        session.execute(
            update(SectionUpdateItem)
            .where(SectionUpdateItem.section_id.in_(empty))
            .values(section_id=None)
        )
        session.execute(delete(Section).where(Section.id.in_(empty)))
        stats.sections_deleted += len(empty)
    session.flush()
    return keys


def _search_documents(session: Session, title_id: int, sections: set[int]) -> list[dict]:
    """A search document for every version the sections hold now. A version
    is current when the newest release point that maps the section maps it."""
    if not sections:
        return []
    rows = session.execute(
        select(
            Section.identifier,
            SectionVersion.id,
            SectionVersion.section_id,
            SectionVersion.num,
            SectionVersion.heading,
            SectionVersion.xml,
            SectionVersion.status,
            SectionVersion.first_release_id,
            SectionReleaseMap.parent_identifier,
            SectionReleaseMap.seq_in_title,
            ReleasePoint.seq,
        )
        .select_from(SectionReleaseMap)
        .join(SectionVersion, SectionVersion.id == SectionReleaseMap.section_version_id)
        .join(Section, Section.id == SectionVersion.section_id)
        .join(ReleasePoint, ReleasePoint.id == SectionReleaseMap.release_id)
        .where(SectionVersion.section_id.in_(sorted(sections)))
        .order_by(SectionVersion.id, ReleasePoint.seq.desc())
    ).all()
    if not rows:
        return []
    first = {
        release_id: (seq, label)
        for release_id, seq, label in session.execute(
            select(ReleasePoint.id, ReleasePoint.seq, ReleasePoint.label).where(
                ReleasePoint.id.in_(sorted({row[7] for row in rows}))
            )
        )
    }
    newest: dict[int, int] = {}
    for row in rows:
        newest[row[2]] = max(newest.get(row[2], row[10]), row[10])
    claimed: dict[tuple[str, int], set[int]] = {}
    for row in rows:
        claimed.setdefault((row[0], row[7]), set()).add(row[1])
    documents: list[dict] = []
    seen: set[int] = set()
    for (
        identifier,
        version_id,
        section_id,
        num,
        heading,
        xml,
        status,
        first_release_id,
        parent_identifier,
        seq_in_title,
        mapped_seq,
    ) in rows:
        if version_id in seen:
            continue  # the first row of a version is its newest release point
        seen.add(version_id)
        first_seq, first_label = first[first_release_id]
        documents.append(
            {
                "identifier": identifier,
                "version_id": version_id,
                "num": num,
                "heading": heading,
                "xml": xml,
                "status": status,
                "parent_identifier": parent_identifier,
                "seq_in_title": seq_in_title,
                "id_collision": len(claimed[(identifier, first_release_id)]) > 1,
                "first_release_id": first_release_id,
                "first_release_seq": first_seq,
                "first_release_label": first_label,
                "is_current": mapped_seq == newest[section_id],
            }
        )
    # A superseded text is written before the one in force, so where two
    # versions share a document the one in force is the one the index keeps.
    documents.sort(key=lambda document: document["is_current"])
    return documents


def repair_title(
    session: Session,
    title_id: int,
    title_num: str,
    cut: dict[int, set[int]],
    stats: NestedStats,
    *,
    releases_dir: Path = DOWNLOAD_DIR,
    on_event: OnEvent = None,
) -> None:
    """Read again every release point of one title that maps a cut version.
    Commits a release point at a time, then everything else at once."""
    say = on_event or (lambda _line: None)
    cut_ids = {version_id for versions in cut.values() for version_id in versions}
    cut_identifiers = set(
        session.scalars(select(Section.identifier).where(Section.id.in_(sorted(cut))))
    )
    mapped_at = _mapped_at(session, cut_ids)
    known: dict[int, dict[bytes, _KnownVersion]] = {}
    touched: set[int] = set(cut)
    read = 0

    for load in _loads(session, title_id):
        if load.release_id not in mapped_at:
            continue
        name = f"{title_num}@{load.label}"
        if load.method == SECTIONS_METHOD:
            stats.left.append(f"{name} (assembled from the classification tables)")
            continue
        zip_path = zip_target(load.label, _file_form(title_num), dest_dir=releases_dir)
        if not zip_path.exists():
            stats.left.append(f"{name} (no file on disk)")
            continue
        with _extracted(zip_path) as xml_path:
            reading = read_file(xml_path, cut_identifiers)
        touched |= repair_release(
            session,
            title_id=title_id,
            load=load,
            reading=reading,
            cut_identifiers=cut_identifiers,
            known=known,
            stats=stats,
        )
        session.commit()
        session.expunge_all()
        read += 1
    stats.releases_read += read

    # The sections whose stored rows the loop wrote, in this run or in one that
    # was stopped: the cut sections and the sections their texts set out now.
    # Every version of theirs that no release point maps goes.
    touched |= _set_out_by(session, title_id, set(cut))
    with_rows = set(
        session.scalars(
            select(SectionVersionChange.section_id)
            .where(SectionVersionChange.section_id.in_(sorted(touched)))
            .distinct()
        )
    )
    version_changes.clear_change_rows(session, sorted(with_rows))
    deleted_keys = _delete_unmapped(session, _versions_of(session, touched), touched, stats)
    remaining = set(
        session.scalars(select(Section.id).where(Section.id.in_(sorted(touched))))
    )
    recompute = sorted(with_rows & remaining)
    if recompute:
        version_changes.compute_for_sections(session, recompute)
    documents = _search_documents(session, title_id, remaining)
    kept_keys = {(d["identifier"], d["first_release_id"]) for d in documents}
    search_sync.delete_versions(key for key in deleted_keys if key not in kept_keys)
    search_sync.sync_sections(documents)
    session.commit()
    session.expunge_all()
    say(
        f"title {title_num}: {read} release points read again, "
        f"{len(remaining)} sections written"
    )


# ------------------------------------------------------------------- the run


def plan(session: Session, titles: Sequence[str] | None = None) -> dict[int, dict[int, set[int]]]:
    title_ids = None
    if titles:
        title_ids = list(session.scalars(select(Title.id).where(Title.num.in_(list(titles)))))
    return cut_versions(session, title_ids)


def run(
    session: Session,
    *,
    titles: Sequence[str] | None = None,
    dry_run: bool = False,
    releases_dir: Path = DOWNLOAD_DIR,
    on_event: OnEvent = None,
) -> NestedStats:
    """The whole pass over one session."""
    say = on_event or (lambda _line: None)
    stats = NestedStats()
    counted = select(func.count(SectionVersion.id))
    if titles:
        counted = counted.join(Section, Section.id == SectionVersion.section_id).where(
            Section.title_id.in_(select(Title.id).where(Title.num.in_(list(titles))))
        )
    stats.versions_scanned = session.scalar(counted) or 0
    found = plan(session, titles)
    stats.cut_versions = sum(len(v) for sections in found.values() for v in sections.values())
    stats.cut_sections = sum(len(sections) for sections in found.values())
    nums: dict[int, str] = {}
    if found:
        nums = {
            title_id: num
            for title_id, num in session.execute(
                select(Title.id, Title.num).where(Title.id.in_(sorted(found)))
            )
        }
    stats.titles = [nums[title_id] for title_id in sorted(found)]
    say(
        f"scan: {stats.versions_scanned} versions, {stats.cut_versions} cut "
        f"in {stats.cut_sections} sections"
        + (f" of title {', '.join(stats.titles)}" if stats.titles else "")
    )
    for title_id in sorted(found):
        if dry_run:
            for line in _plan_lines(session, title_id, nums[title_id], found[title_id], releases_dir):
                say(line)
            continue
        repair_title(
            session,
            title_id,
            nums[title_id],
            found[title_id],
            stats,
            releases_dir=releases_dir,
            on_event=on_event,
        )
    if stats.left:
        say("left as stored: " + ", ".join(stats.left))
    return stats


def _plan_lines(
    session: Session,
    title_id: int,
    title_num: str,
    cut: dict[int, set[int]],
    releases_dir: Path,
) -> Iterator[str]:
    """What a run would read for one title, for `--dry-run`."""
    cut_ids = {version_id for versions in cut.values() for version_id in versions}
    identifiers = sorted(
        session.scalars(select(Section.identifier).where(Section.id.in_(sorted(cut))))
    )
    yield f"title {title_num}: {', '.join(identifiers)}"
    mapped_at = _mapped_at(session, cut_ids)
    for load in _loads(session, title_id):
        if load.release_id not in mapped_at:
            continue
        if load.method == SECTIONS_METHOD:
            yield f"  {load.label}: assembled from the classification tables, left as stored"
        elif not zip_target(load.label, _file_form(title_num), dest_dir=releases_dir).exists():
            yield f"  {load.label}: no file on disk, left as stored"
        else:
            yield f"  {load.label}: would be read again"
