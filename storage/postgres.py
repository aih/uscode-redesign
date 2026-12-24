"""The Postgres `Repository` implementation — where all the SQL lives.

Everything version-resolution-related is in this file and nothing outside it
(CLAUDE.md architecture rule 1), so the XCiteDB implementation that replaces it
has one file's worth of behaviour to match and a suite of contract tests to match
it against.

Resolution follows PLAN §3 exactly:

  1. `?date=` → newest release point with `currency_date <= date`; `?release=` →
     label match, with a bare `119-102` matching `119-102not101` and saying so.
  2. Longest-prefix match strips a provision path down to its section.
  3. `section_release_map` → the section version that release point publishes.
  4. XPath the fragment out of the stored XML by `@identifier`.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Sequence

from lxml import etree
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.orm import Session, aliased

from db.models import (
    CorpusState,
    GuidMap,
    ReleasePoint,
    Section,
    SectionReleaseMap,
    SectionUpdateItem,
    SectionVersion,
    SectionVersionChange,
    SectionVersionChangeLaw,
    SourceCheck,
    StructureNode,
    Title,
    TitleVersion,
)
from storage.repository import (
    AmbiguousReleaseError,
    CorpusHealth,
    DuplicateOccurrence,
    GuidResolution,
    Neighbors,
    Provision,
    ReleaseNotFoundError,
    ReleaseRef,
    ResolvedRelease,
    SectionResult,
    SectionText,
    SectionVersionInfo,
    SourceCheckInfo,
    TitleInfo,
    TitleSections,
    TocEntry,
    TocResult,
    VersionChangePoints,
    VersionLawRef,
)

_TITLE_IN_IDENTIFIER = re.compile(r"^/us/usc/t(?P<num>[0-9]+[a-zA-Z]?)(?:/|$)")
_MIN_IDENTIFIER_PARTS = 4  # us, usc, tNN, sXX — anything shorter is not a section


def title_num_from_identifier(identifier: str) -> str | None:
    """`/us/usc/t16/s45f/c/5` → `16`. None when the path isn't a US Code path."""
    match = _TITLE_IN_IDENTIFIER.match(identifier)
    return match.group("num") if match else None


_TITLE_NUM = re.compile(r"^(?P<digits>\d+)(?P<suffix>[a-zA-Z]*)$")


def title_sort_key(num: str) -> tuple[int, str]:
    """`'16'` → `(16, '')`, `'5a'` → `(5, 'a')` — the Code's own order.

    `Title.num` is a *string* (`db/models.py`), because `5a` is a title number and
    `5` is a different one. Sorting that column is therefore a trap: Postgres
    collates `1, 10, 11, 11a, 12, … 2, 20, …`, which is what the front page showed
    until this existed. Splitting into (number, suffix) puts each appendix title
    directly after its parent — `5, 5a, 6` — which is where the Code puts it.

    Not to be confused with `_padded`: that is OLRC's *file-naming* form (`05`,
    `18a`) used to match `titles_affected`, and is wrong for ordering because it
    would still be a string comparison, just one that happens to work below 100.
    """
    match = _TITLE_NUM.match(num.strip())
    if not match:
        # An unparseable title number sorts last rather than raising: ordering a
        # list is not the place to discover that ingest wrote something strange.
        return (10**9, num)
    return (int(match.group("digits")), match.group("suffix").lower())


class PostgresRepository:
    """`Repository` over the Day-1 Postgres schema."""

    def __init__(self, session: Session):
        self._session = session

    def corpus_generation(self) -> int:
        """`corpus_state`'s single row, bumped by migration `a3f8c2d1e6b7`'s
        triggers inside every corpus-writing transaction (ADR-0078)."""
        found = self._session.scalar(
            select(CorpusState.generation).where(CorpusState.id == 1)
        )
        return found if found is not None else 0

    # ------------------------------------------------------------------ releases

    def resolve_release(
        self,
        *,
        label: str | None = None,
        on_date: datetime.date | None = None,
        title_num: str | None = None,
    ) -> ResolvedRelease:
        if label:
            return self._resolve_label(label)
        if on_date:
            return self._resolve_date(on_date)
        return ResolvedRelease(release=self._latest_release(title_num))

    def _resolve_label(self, label: str) -> ResolvedRelease:
        exact = self._session.scalars(
            select(ReleasePoint).where(ReleasePoint.label == label)
        ).first()
        if exact is not None:
            return ResolvedRelease(release=self._ref(exact), requested_label=label)

        # A bare `119-102` is not a published release point; `119-102not101` is.
        # Prefix-match so citations written the obvious way still resolve, and hand
        # back a note rather than pretending the labels were the same thing.
        candidates = list(
            self._session.scalars(
                select(ReleasePoint)
                .where(ReleasePoint.label.startswith(f"{label}not"))
                .order_by(ReleasePoint.seq)
            )
        )
        if not candidates:
            raise ReleaseNotFoundError(f"no release point labelled {label!r}")
        if len(candidates) > 1:
            raise AmbiguousReleaseError(label, [c.label for c in candidates])
        release = candidates[0]
        return ResolvedRelease(
            release=self._ref(release),
            requested_label=label,
            note=(
                f"{label} was published as {release.label} — Public Law "
                f"{release.congress}-{release.law_num} except "
                + ", ".join(f"{release.congress}-{n}" for n in release.excluded_laws)
                + "."
            ),
        )

    def _resolve_date(self, on_date: datetime.date) -> ResolvedRelease:
        release = self._session.scalars(
            select(ReleasePoint)
            .where(ReleasePoint.currency_date <= on_date)
            .order_by(ReleasePoint.seq.desc())
            .limit(1)
        ).first()
        if release is None:
            earliest = self._session.scalars(
                select(ReleasePoint).order_by(ReleasePoint.seq).limit(1)
            ).first()
            raise ReleaseNotFoundError(
                f"no release point on or before {on_date.isoformat()}"
                + (f"; the earliest is {earliest.currency_date}" if earliest else "")
            )
        note = None
        if release.currency_date != on_date:
            note = (
                f"{on_date.isoformat()} falls between release points; showing "
                f"{release.label}, current through {release.currency_date.isoformat()}."
            )
        return ResolvedRelease(
            release=self._ref(release), requested_date=on_date, note=note
        )

    def _latest_release(self, title_num: str | None = None) -> ReleaseRef:
        statement: Select = select(ReleasePoint).order_by(ReleasePoint.seq.desc()).limit(1)
        if title_num is not None:
            title = self._title(title_num)
            if title is not None:
                statement = (
                    select(ReleasePoint)
                    .join(TitleVersion, TitleVersion.release_id == ReleasePoint.id)
                    .where(TitleVersion.title_id == title.id, _load_finished())
                    .order_by(ReleasePoint.seq.desc())
                    .limit(1)
                )
        release = self._session.scalars(statement).first()
        if release is None:
            raise ReleaseNotFoundError("no release points are loaded")
        return self._ref(release)

    def list_releases(self, *, title_num: str | None = None) -> list[ReleaseRef]:
        ingested: dict[int, list[str]] = {}
        for release_id, num in self._session.execute(
            select(TitleVersion.release_id, Title.num)
            .join(Title, Title.id == TitleVersion.title_id)
            .where(_load_finished())
        ).all():
            ingested.setdefault(release_id, []).append(num)

        statement = select(ReleasePoint).order_by(ReleasePoint.seq.desc())
        if title_num is not None:
            statement = statement.where(
                ReleasePoint.titles_affected.any(_padded(title_num))
            )
        return [
            self._ref(release, ingested.get(release.id, []))
            for release in self._session.scalars(statement)
        ]

    def last_source_check(self) -> SourceCheckInfo | None:
        row = self._session.scalars(
            select(SourceCheck).order_by(SourceCheck.checked_at.desc()).limit(1)
        ).first()
        if row is None:
            return None
        return SourceCheckInfo(
            checked_at=row.checked_at,
            source_url=row.source_url,
            ok=row.ok,
            release_points_seen=row.release_points_seen,
            new_labels=tuple(row.new_labels or ()),
            latest_label=row.latest_label,
            latest_currency_date=row.latest_currency_date,
            error=row.error,
            current_through_law=row.current_through_law,
            current_through_date=row.current_through_date,
        )

    def corpus_health(self) -> CorpusHealth:
        incomplete = self._session.execute(
            select(ReleasePoint.label, Title.num)
            .select_from(TitleVersion)
            .join(ReleasePoint, ReleasePoint.id == TitleVersion.release_id)
            .join(Title, Title.id == TitleVersion.title_id)
            .where(TitleVersion.sections_loaded.is_(None))
            .order_by(ReleasePoint.seq, Title.num)
        ).all()

        # Every completed (release, title) pair, in the padded form the
        # inventory's `titles_affected` uses (`05`, `18a`), so the two compare.
        complete: dict[int, set[str]] = {}
        for release_id, num in self._session.execute(
            select(TitleVersion.release_id, Title.num)
            .join(Title, Title.id == TitleVersion.title_id)
            .where(_load_finished())
        ).all():
            complete.setdefault(release_id, set()).add(_padded(num))

        releases = list(
            self._session.scalars(select(ReleasePoint).order_by(ReleasePoint.seq.desc()))
        )
        # Walk newest first until a release point every changed title is loaded
        # at; the gaps above it are the ones a reader is missing.
        newest_complete: ReleasePoint | None = None
        unloaded: list[tuple[int, str, str]] = []
        for release in releases:
            affected = [_padded(t) for t in (release.titles_affected or ())]
            held = complete.get(release.id, set())
            missing = [t for t in affected if t not in held]
            if not missing:
                newest_complete = release
                break
            unloaded.extend((release.seq, release.label, t) for t in missing)
        unloaded.sort(key=lambda row: (row[0], title_sort_key(row[2].lstrip("0"))))

        return CorpusHealth(
            incomplete_loads=tuple(f"{label}/{num}" for label, num in incomplete),
            unloaded_titles=tuple(
                f"{label}/{title.lstrip('0') or '0'}" for _seq, label, title in unloaded
            ),
            newest_complete_label=newest_complete.label if newest_complete else None,
        )

    def list_titles(self) -> list[TitleInfo]:
        releases: dict[int, list[tuple[int, str]]] = {}
        for title_id, seq, label in self._session.execute(
            select(TitleVersion.title_id, ReleasePoint.seq, ReleasePoint.label)
            .join(ReleasePoint, ReleasePoint.id == TitleVersion.release_id)
            .where(_load_finished())
        ).all():
            releases.setdefault(title_id, []).append((seq, label))
        # Ordered here, not in SQL: `Title.num` is a string, so `ORDER BY` gives
        # `1, 10, 11, 11a, 12, … 2, 20` (see `title_sort_key`). Fifty-eight rows
        # is not a sort worth pushing into Postgres to get wrong.
        return [
            TitleInfo(
                num=title.num,
                name=title.name,
                is_positive_law=title.is_positive_law,
                ingested_releases=tuple(
                    label for _seq, label in sorted(releases.get(title.id, []))
                ),
            )
            for title in sorted(
                self._session.scalars(select(Title)), key=lambda t: title_sort_key(t.num)
            )
        ]

    def title_sections(self, title_num: str) -> TitleSections | None:
        title = self._title(title_num)
        if title is None:
            return None
        newest = self._session.scalars(
            select(ReleasePoint)
            .join(TitleVersion, TitleVersion.release_id == ReleasePoint.id)
            .where(TitleVersion.title_id == title.id, _load_finished())
            .order_by(ReleasePoint.seq.desc())
            .limit(1)
        ).first()
        if newest is None:
            return None
        # A section's `initial` change row is its earliest version group, and
        # that row's window ends at the first release point mapped to the
        # group (ADR-0074): the first release point the corpus holds the
        # section at, without a pass over `section_release_map`.
        first = aliased(ReleasePoint)
        rows = self._session.execute(
            select(
                Section.identifier,
                SectionVersion.num,
                SectionVersion.heading,
                SectionVersion.status,
                SectionVersion.content_hash,
                first.label,
            )
            .join(SectionVersion, SectionVersion.section_id == Section.id)
            .join(
                SectionReleaseMap,
                SectionReleaseMap.section_version_id == SectionVersion.id,
            )
            .outerjoin(
                SectionVersionChange,
                and_(
                    SectionVersionChange.section_id == Section.id,
                    SectionVersionChange.change_kind == "initial",
                ),
            )
            .outerjoin(first, first.id == SectionVersionChange.window_to_release_id)
            .where(
                SectionReleaseMap.release_id == newest.id,
                Section.title_id == title.id,
            )
            # The order `_occurrences` reads a repeated identifier in, so the
            # one kept below is the one a section answer carries (ADR-0021).
            .order_by(SectionReleaseMap.seq_in_title, SectionVersion.id)
        ).all()
        sections: dict[str, SectionText] = {}
        for identifier, num, heading, status, content_hash, first_label in rows:
            sections.setdefault(
                identifier,
                SectionText(
                    identifier=identifier,
                    num=num,
                    heading=heading,
                    status=status,
                    content_hash=content_hash.hex(),
                    first_release=first_label,
                ),
            )
        return TitleSections(
            num=title.num,
            name=title.name,
            is_positive_law=title.is_positive_law,
            release=self._ref(newest),
            sections=tuple(sections.values()),
        )

    # ------------------------------------------------------------------ sections

    def get_section(
        self, identifier: str, release: ResolvedRelease
    ) -> SectionResult | None:
        match = self._longest_prefix_section(identifier)
        if match is None:
            return None
        section, remainder = match

        served_from = self._served_from(section.title_id, release.release)
        if served_from is None:
            return None
        # Ordered, and every row taken rather than the first: the source publishes
        # a handful of identifiers more than once at the same release point, and
        # an unordered `.first()` served whichever one Postgres happened to hand
        # back — for /us/usc/t19/s2502 at 117-80 that was a coin flip between an
        # empty stub and the real section. All occurrences are returned in source
        # reading order and the reader shows them all (ADR-0021).
        rows = self._occurrences(section.id, served_from.id)
        absent_from: ReleasePoint | None = None
        if not rows:
            # The title is loaded here and this section is not in it. It may
            # have been at an earlier release point — renumbered, transferred,
            # a range re-cut — so answer with the most recent text it had, and
            # say which release point lacks it (ADR-0083). A request for a
            # release point *before* the section existed finds nothing older
            # and stays a 404, which is the other answer and a different one.
            last = self._last_release_holding(section.id, served_from.seq)
            if last is None:
                return None
            absent_from, served_from = served_from, last
            rows = self._occurrences(section.id, served_from.id)
            if not rows:  # pragma: no cover - the map row just found it
                return None
        version, placement = rows[0]

        title = self._session.get(Title, section.title_id)
        first_seen = self._session.get(ReleasePoint, version.first_release_id)
        assert title is not None and first_seen is not None

        guid = self._guid_for(section.identifier, served_from.id)
        assembled_from, fetched_for = self._assembly(section.id, section.title_id, served_from.id)
        if guid is None and assembled_from is not None:
            # A section an assembled load carried forward has no guid of its
            # own at that release point (ADR-0095); the one it had where it was
            # carried from pins the same text.
            guid = self._carried_guid_for(section.identifier, section.title_id, assembled_from)
        duplicates = tuple(
            DuplicateOccurrence(
                num=other.num,
                heading=other.heading,
                status=other.status,
                xml=other.xml,
                content_hash=other.content_hash.hex(),
                # The guid_map holds one row per (identifier, release), so a
                # repeated identifier cannot be told apart there — every
                # occurrence reports the same guid, which is the source's own
                # ambiguity showing through rather than ours to invent around.
                guid=guid,
                seq_in_title=other_placement.seq_in_title,
                source_credit=other.source_credit,
            )
            for other, other_placement in rows[1:]
        )

        return SectionResult(
            identifier=section.identifier,
            title_num=title.num,
            num=version.num,
            heading=version.heading,
            status=version.status,
            xml=version.xml,
            content_hash=version.content_hash.hex(),
            source_credit=version.source_credit,
            seq_in_title=placement.seq_in_title,
            parent_identifier=placement.parent_identifier,
            ancestors=self._breadcrumb(placement.parent_identifier),
            guid=guid,
            release=release.release,
            served_from=self._ref(served_from),
            content_first_seen=self._ref(first_seen),
            provision=(
                self._provision_across(rows, identifier) if remainder else None
            ),
            absent_from=self._ref(absent_from) if absent_from is not None else None,
            assembled_from=self._ref(assembled_from) if assembled_from is not None else None,
            fetched_for=fetched_for,
            duplicates=duplicates,
        )

    def _assembly(
        self, section_id: int, title_id: int, release_id: int
    ) -> tuple[ReleasePoint | None, tuple[str, ...]]:
        """For a title assembled from the classification tables at
        `release_id` (ADR-0095): the release point its unchanged sections were
        carried from, and the laws that sent this section to be fetched."""
        base_id = self._session.scalar(
            select(TitleVersion.base_release_id).where(
                TitleVersion.title_id == title_id,
                TitleVersion.release_id == release_id,
                TitleVersion.load_method == "sections",
            )
        )
        if base_id is None:
            return None, ()
        laws = self._session.execute(
            select(SectionUpdateItem.pl_congress, SectionUpdateItem.pl_num)
            .where(
                SectionUpdateItem.release_id == release_id,
                SectionUpdateItem.section_id == section_id,
                SectionUpdateItem.outcome != "not-found",
                SectionUpdateItem.pl_congress.is_not(None),
            )
            .distinct()
            .order_by(SectionUpdateItem.pl_congress, SectionUpdateItem.pl_num)
        ).all()
        return (
            self._session.get(ReleasePoint, base_id),
            tuple(f"{congress}-{num}" for congress, num in laws),
        )

    def _carried_guid_for(
        self, identifier: str, title_id: int, base: ReleasePoint
    ) -> str | None:
        """The guid at `base`, or — when `base` was itself assembled and carried
        the section too — at the release point it was carried from, and so on.
        Each step is one `(release_id, identifier)` probe of the guid_map index."""
        release: ReleasePoint | None = base
        for _hop in range(64):
            if release is None:
                return None
            guid = self._guid_for(identifier, release.id)
            if guid is not None:
                return guid
            base_id = self._session.scalar(
                select(TitleVersion.base_release_id).where(
                    TitleVersion.title_id == title_id,
                    TitleVersion.release_id == release.id,
                    TitleVersion.load_method == "sections",
                )
            )
            release = self._session.get(ReleasePoint, base_id) if base_id else None
        return None

    def _occurrences(
        self, section_id: int, release_id: int
    ) -> Sequence[tuple[SectionVersion, SectionReleaseMap]]:
        """Every element published under the section's identifier at one release
        point, in source reading order (ADR-0021)."""
        return self._session.execute(
            select(SectionVersion, SectionReleaseMap)
            .join(
                SectionReleaseMap,
                SectionReleaseMap.section_version_id == SectionVersion.id,
            )
            .where(
                SectionVersion.section_id == section_id,
                SectionReleaseMap.release_id == release_id,
            )
            .order_by(SectionReleaseMap.seq_in_title, SectionVersion.id)
        ).all()

    def _last_release_holding(self, section_id: int, before_seq: int) -> ReleasePoint | None:
        """The newest release point strictly before `before_seq` at which the
        section is published — what a section absent from the current release
        point falls back to (ADR-0083)."""
        return self._session.scalars(
            select(ReleasePoint)
            .join(SectionReleaseMap, SectionReleaseMap.release_id == ReleasePoint.id)
            .join(
                SectionVersion,
                SectionVersion.id == SectionReleaseMap.section_version_id,
            )
            .where(SectionVersion.section_id == section_id, ReleasePoint.seq < before_seq)
            .order_by(ReleasePoint.seq.desc())
            .limit(1)
        ).first()

    def _provision_across(
        self, rows: Sequence[tuple[SectionVersion, SectionReleaseMap]], identifier: str
    ) -> Provision | None:
        """Find the requested sub-provision in whichever occurrence carries it.

        With a repeated identifier the target may live in the second element and
        not the first — the empty "Purposes" stub of t19/s2502 has no `(c)(5)` to
        highlight, the real section does. Searching in source order and keeping
        the first hit means a deep link still lands on text.
        """
        attempts = [self._extract_provision(version.xml, identifier) for version, _ in rows]
        # `_extract_provision` always returns a Provision — `found=False` when the
        # XPath missed — so the test is `.found`, not `is not None`. Checking for
        # None instead stopped at the first occurrence and reported "no such
        # provision" whenever an empty stub sorted ahead of the real section.
        for attempt in attempts:
            if attempt.found:
                return attempt
        return attempts[0] if attempts else None

    def _longest_prefix_section(self, identifier: str) -> tuple[Section, str] | None:
        """PLAN §3 step 2, in one query: try every prefix, keep the longest hit."""
        parts = identifier.strip("/").split("/")
        prefixes = [
            "/" + "/".join(parts[:length])
            for length in range(len(parts), _MIN_IDENTIFIER_PARTS - 1, -1)
        ]
        if not prefixes:
            return None
        found = {
            section.identifier: section
            for section in self._session.scalars(
                select(Section).where(Section.identifier.in_(prefixes))
            )
        }
        for prefix in prefixes:  # longest first
            section = found.get(prefix)
            if section is not None:
                return section, identifier[len(prefix) :]
        return None

    @staticmethod
    def _extract_provision(section_xml: str, identifier: str) -> Provision:
        """PLAN §3 step 4: XPath the provision out of its section by `@identifier`.

        Sub-section provisions are not stored separately (ADR-0001) — they are cut
        from the section on request, and the section always comes back with them so
        the reader keeps context.
        """
        root = etree.fromstring(section_xml.encode("utf-8"))
        matches = root.xpath("//*[@identifier=$wanted]", wanted=identifier)
        if not matches:
            return Provision(identifier=identifier, found=False)
        return Provision(
            identifier=identifier,
            found=True,
            xml=etree.tostring(matches[0], encoding="unicode", with_tail=False),
        )

    def resolve_id(self, guid: str) -> GuidResolution | None:
        entry = self._session.get(GuidMap, guid)
        if entry is None:
            return None
        release = self._session.get(ReleasePoint, entry.release_id)
        assert release is not None

        node = self._session.scalars(
            select(StructureNode).where(StructureNode.identifier == entry.identifier)
        ).first()
        section = None
        if node is None:
            match = self._longest_prefix_section(entry.identifier)
            section = match[0] if match else None

        return GuidResolution(
            guid=guid,
            identifier=entry.identifier,
            release=self._ref(release),
            is_section=section is not None and section.identifier == entry.identifier,
            section_identifier=section.identifier if section is not None else None,
        )

    # ---------------------------------------------------------------------- toc

    def get_toc(self, identifier: str, release: ResolvedRelease) -> TocResult | None:
        node = self._session.scalars(
            select(StructureNode).where(StructureNode.identifier == identifier)
        ).first()
        if node is None:
            return None
        served_from = self._served_from(node.title_id, release.release)
        if served_from is None:
            return None

        children = [
            _node_entry(child)
            for child in self._session.scalars(
                select(StructureNode)
                .join(ReleasePoint, ReleasePoint.id == StructureNode.first_release_id)
                .where(
                    StructureNode.parent_id == node.id,
                    # A chapter added later must not appear in an earlier TOC. The
                    # converse — a node gone from a later release point — is not
                    # inferred: see ADR-0006.
                    ReleasePoint.seq <= served_from.seq,
                )
                .order_by(StructureNode.seq)
            )
        ]
        sections = [
            TocEntry(
                identifier=section_identifier,
                level="section",
                num=num,
                heading=heading,
                status=status,
                is_section=True,
            )
            for section_identifier, num, heading, status in self._session.execute(
                select(
                    Section.identifier,
                    SectionVersion.num,
                    SectionVersion.heading,
                    SectionVersion.status,
                )
                .join(SectionVersion, SectionVersion.section_id == Section.id)
                .join(
                    SectionReleaseMap,
                    SectionReleaseMap.section_version_id == SectionVersion.id,
                )
                .where(
                    SectionReleaseMap.release_id == served_from.id,
                    SectionReleaseMap.parent_identifier == identifier,
                )
                .order_by(SectionReleaseMap.seq_in_title)
            ).all()
        ]

        return TocResult(
            node=_node_entry(node),
            ancestors=tuple(self._ancestors(node)),
            children=tuple(children),
            sections=tuple(sections),
            release=release.release,
            served_from=self._ref(served_from),
        )

    def _breadcrumb(self, parent_identifier: str | None) -> tuple[TocEntry, ...]:
        """The chain from the title root down to `parent_identifier`, inclusive.

        This is what a section page's breadcrumbs are, and it used to cost the
        reader a whole `get_toc` on the parent — two multi-table joins returning
        every section in the chapter — to keep the two fields it needed
        (PLAN Day 6b). Here it is the `_ancestors` walk plus the parent itself:
        a handful of primary-key lookups on `structure_nodes`.
        """
        if parent_identifier is None:
            return ()
        parent = self._session.scalars(
            select(StructureNode).where(StructureNode.identifier == parent_identifier)
        ).first()
        if parent is None:
            return ()
        return (*self._ancestors(parent), _node_entry(parent))

    def _ancestors(self, node: StructureNode) -> list[TocEntry]:
        chain: list[TocEntry] = []
        current = node
        while current.parent_id is not None:
            parent = self._session.get(StructureNode, current.parent_id)
            if parent is None:  # pragma: no cover - parent_id is a foreign key
                break
            chain.append(_node_entry(parent))
            current = parent
        chain.reverse()
        return chain

    # ---------------------------------------------------------------- neighbours

    def neighbors(self, identifier: str, release: ResolvedRelease) -> Neighbors | None:
        match = self._longest_prefix_section(identifier)
        if match is None:
            return None
        section, _remainder = match
        served_from = self._served_from(section.title_id, release.release)
        if served_from is None:
            return None

        # A section can hold more than one place in reading order: where the source
        # repeats an identifier (ADR-0021), each occurrence has its own
        # `seq_in_title`. `scalar_one_or_none` raised outright on those — a 500 on
        # every affected section page — so all the positions are taken and the
        # neighbours bracket the group: what precedes the first occurrence, and
        # what follows the last.
        seqs = sorted(
            self._session.scalars(
                select(SectionReleaseMap.seq_in_title)
                .join(
                    SectionVersion,
                    SectionVersion.id == SectionReleaseMap.section_version_id,
                )
                .where(
                    SectionVersion.section_id == section.id,
                    SectionReleaseMap.release_id == served_from.id,
                )
            ).all()
        )
        if not seqs:
            return None

        return Neighbors(
            identifier=section.identifier,
            previous=self._neighbor(section.title_id, served_from.id, seqs[0], before=True),
            next=self._neighbor(section.title_id, served_from.id, seqs[-1], before=False),
            release=release.release,
            served_from=self._ref(served_from),
        )

    def _neighbor(
        self, title_id: int, release_id: int, seq: int, *, before: bool
    ) -> TocEntry | None:
        """The adjacent section in reading order — repealed and omitted included.

        Gotcha 9: they keep their place in the Code and in the reader, badged.
        """
        condition = (
            SectionReleaseMap.seq_in_title < seq
            if before
            else SectionReleaseMap.seq_in_title > seq
        )
        order = (
            SectionReleaseMap.seq_in_title.desc()
            if before
            else SectionReleaseMap.seq_in_title.asc()
        )
        row = self._session.execute(
            select(
                Section.identifier,
                SectionVersion.num,
                SectionVersion.heading,
                SectionVersion.status,
            )
            .join(SectionVersion, SectionVersion.section_id == Section.id)
            .join(
                SectionReleaseMap,
                SectionReleaseMap.section_version_id == SectionVersion.id,
            )
            .where(
                Section.title_id == title_id,
                SectionReleaseMap.release_id == release_id,
                condition,
            )
            .order_by(order)
            .limit(1)
        ).first()
        if row is None:
            return None
        identifier, num, heading, status = row
        return TocEntry(
            identifier=identifier,
            level="section",
            num=num,
            heading=heading,
            status=status,
            is_section=True,
        )

    # ------------------------------------------------------------------ versions

    def labels(
        self, identifiers: Sequence[str], release: ResolvedRelease
    ) -> dict[str, TocEntry]:
        """Many identifiers, one query — the whole point (see the protocol).

        The identifiers are grouped by title first, because "which release point
        publishes this" is answered per title: a page of Title 16 can cite Title
        54, and Title 54 may be ingested at different release points or not at
        all. That is a handful of cheap lookups over the titles a page mentions —
        typically one or two — followed by a single query for the labels
        themselves, rather than one query per reference.
        """
        wanted = {identifier for identifier in identifiers if identifier}
        if not wanted:
            return {}

        by_title: dict[str, set[str]] = {}
        for identifier in wanted:
            title_num = title_num_from_identifier(identifier)
            if title_num is not None:
                by_title.setdefault(title_num, set()).add(identifier)

        scopes = []
        for title_num, in_title in by_title.items():
            title = self._title(title_num)
            if title is None:
                continue
            served_from = self._served_from(title.id, release.release)
            if served_from is None:
                continue
            scopes.append(
                and_(
                    Section.title_id == title.id,
                    SectionReleaseMap.release_id == served_from.id,
                    Section.identifier.in_(in_title),
                )
            )
        if not scopes:
            return {}

        rows = self._session.execute(
            select(
                Section.identifier,
                SectionVersion.num,
                SectionVersion.heading,
                SectionVersion.status,
            )
            .join(SectionVersion, SectionVersion.section_id == Section.id)
            .join(
                SectionReleaseMap,
                SectionReleaseMap.section_version_id == SectionVersion.id,
            )
            .where(or_(*scopes))
        ).all()

        return {
            identifier: TocEntry(
                identifier=identifier,
                level="section",
                num=num,
                heading=heading,
                status=status,
                is_section=True,
            )
            for identifier, num, heading, status in rows
        }

    def versions(self, identifier: str) -> list[SectionVersionInfo]:
        match = self._longest_prefix_section(identifier)
        if match is None:
            return []
        section, _remainder = match

        # The whole release row rather than (seq, label): the entry carries
        # each release point as a ref, so a caller can place it in time
        # without fetching the release list (ADR-0084). A section is mapped
        # to at most one row per release point, so this is bounded by the
        # inventory.
        published: dict[int, list[tuple[int, ReleasePoint]]] = {}
        for version_id, release in self._session.execute(
            select(SectionReleaseMap.section_version_id, ReleasePoint)
            .join(ReleasePoint, ReleasePoint.id == SectionReleaseMap.release_id)
            .join(
                SectionVersion,
                SectionVersion.id == SectionReleaseMap.section_version_id,
            )
            .where(SectionVersion.section_id == section.id)
        ).all():
            published.setdefault(version_id, []).append((release.seq, release))
        for mapped in published.values():
            mapped.sort(key=lambda pair: pair[0])

        changes, laws = self._version_changes(section.id)

        rows = self._session.execute(
            select(SectionVersion, ReleasePoint)
            .join(ReleasePoint, ReleasePoint.id == SectionVersion.first_release_id)
            .where(SectionVersion.section_id == section.id)
        ).all()
        # Order by the earliest release each group is *mapped* to, never by
        # `first_release_id`'s seq: an incremental load attaches earlier
        # releases to a group without lowering `first_release_id` (ADR-0066 —
        # t16 § 45f's newest group carries first_seen 119-99 while its own
        # releases run from 117-80). Tie-break by version id so the order is
        # deterministic.
        rows.sort(
            key=lambda row: (
                published[row[0].id][0][0] if row[0].id in published else row[1].seq,
                row[0].id,
            )
        )
        return [
            SectionVersionInfo(
                content_hash=version.content_hash.hex(),
                first_seen=self._ref(first_release),
                releases=tuple(
                    release.label for _seq, release in published.get(version.id, [])
                ),
                num=version.num,
                heading=version.heading,
                status=version.status,
                published=tuple(
                    self._ref(release) for _seq, release in published.get(version.id, [])
                ),
                **self._change_fields(
                    changes.get(version.id), laws.get(version.id, [])
                ),
            )
            for version, first_release in rows
        ]

    def change_points(self, version_ids: Sequence[int]) -> dict[int, VersionChangePoints]:
        ids = sorted({int(version_id) for version_id in version_ids})
        if not ids:
            return {}
        arrivals = self._session.execute(
            select(
                SectionVersionChange.to_version_id,
                SectionVersionChange.section_id,
                SectionVersionChange.change_kind,
                ReleasePoint,
            )
            .join(ReleasePoint, ReleasePoint.id == SectionVersionChange.window_to_release_id)
            .where(SectionVersionChange.to_version_id.in_(ids))
        ).all()
        if not arrivals:
            return {}

        # Every text arrival of the sections on the page, oldest first. A
        # handful per section: 7.8% of transitions change the text.
        text_arrivals: dict[int, list[ReleasePoint]] = {}
        for section_id, release in self._session.execute(
            select(SectionVersionChange.section_id, ReleasePoint)
            .join(ReleasePoint, ReleasePoint.id == SectionVersionChange.window_to_release_id)
            .where(
                SectionVersionChange.section_id.in_({row[1] for row in arrivals}),
                SectionVersionChange.change_kind.in_(("initial", "text")),
            )
        ).all():
            text_arrivals.setdefault(section_id, []).append(release)
        for releases in text_arrivals.values():
            releases.sort(key=lambda release: release.seq)

        points: dict[int, VersionChangePoints] = {}
        for version_id, section_id, change_kind, arrived in arrivals:
            text_since = None
            for release in text_arrivals.get(section_id, []):
                if release.seq > arrived.seq:
                    break
                text_since = release
            points[version_id] = VersionChangePoints(
                text_since=self._ref(text_since) if text_since else None,
                changed_at=self._ref(arrived),
                change_kind=change_kind,
            )
        return points

    def _version_changes(
        self, section_id: int
    ) -> tuple[dict[int, SectionVersionChange], dict[int, list[VersionLawRef]]]:
        """The section's change rows and their attributed laws, both keyed by
        the arriving version id (ADR-0074). Both empty on a corpus that was
        loaded but never back-filled."""
        changes = {
            change.to_version_id: change
            for change in self._session.scalars(
                select(SectionVersionChange).where(
                    SectionVersionChange.section_id == section_id
                )
            )
        }
        laws: dict[int, list[VersionLawRef]] = {}
        if changes:
            version_of = {
                change.id: change.to_version_id for change in changes.values()
            }
            for law in self._session.scalars(
                select(SectionVersionChangeLaw)
                .where(SectionVersionChangeLaw.change_id.in_(version_of.keys()))
                .order_by(
                    SectionVersionChangeLaw.pl_congress,
                    SectionVersionChangeLaw.pl_num,
                )
            ):
                laws.setdefault(version_of[law.change_id], []).append(
                    VersionLawRef(
                        pl_congress=law.pl_congress,
                        pl_num=law.pl_num,
                        in_classification=law.in_classification,
                        is_note_classification=law.is_note_classification,
                        in_source_credit=law.in_source_credit,
                        classification_actions=tuple(law.classification_actions or ()),
                    )
                )
        return changes, laws

    @staticmethod
    def _change_fields(
        change: SectionVersionChange | None, laws: list[VersionLawRef]
    ) -> dict:
        """`SectionVersionInfo`'s annotation kwargs — all `None` (and no laws)
        when the version group has no change row."""
        if change is None:
            return {}
        return {
            "change_kind": change.change_kind,
            "text_changed": change.text_changed,
            "notes_changed": change.notes_changed,
            "status_changed": change.status_changed,
            "concurrent": change.concurrent,
            "attribution": change.attribution,
            "laws": tuple(laws),
        }

    # ----------------------------------------------------------------- internals

    def _title(self, num: str) -> Title | None:
        return self._session.scalars(select(Title).where(Title.num == num)).first()

    def _served_from(self, title_id: int, release: ReleaseRef) -> ReleasePoint | None:
        """The newest *completely* loaded release point at or before `release` for
        this title.

        This is the whole reason a request for a release point we never ingested
        still answers: release points republish every title but change few, so the
        last ingested one before it holds the same text (gotcha 10). What must not
        happen is answering *silently* — callers compare `served_from` to `release`.

        Completely loaded, because a `title_versions` row exists from the first
        commit of a load and its sections arrive over the following minutes or
        hours (`sections_loaded` is stamped last, ADR-0014). A load that died in
        between leaves the row and none of the sections, and serving from it is
        serving an empty title (ADR-0082).
        """
        return self._session.scalars(
            select(ReleasePoint)
            .join(TitleVersion, TitleVersion.release_id == ReleasePoint.id)
            .where(
                TitleVersion.title_id == title_id,
                ReleasePoint.seq <= release.seq,
                _load_finished(),
            )
            .order_by(ReleasePoint.seq.desc())
            .limit(1)
        ).first()

    def _guid_for(self, identifier: str, release_id: int) -> str | None:
        return self._session.execute(
            select(GuidMap.guid)
            .where(GuidMap.release_id == release_id, GuidMap.identifier == identifier)
            .limit(1)
        ).scalar_one_or_none()

    @staticmethod
    def _ref(release: ReleasePoint, ingested_titles: list[str] | None = None) -> ReleaseRef:
        return ReleaseRef(
            label=release.label,
            currency_date=release.currency_date,
            seq=release.seq,
            congress=release.congress,
            law_num=release.law_num,
            excluded_laws=tuple(release.excluded_laws or ()),
            update_num=release.update_num,
            # `titles_affected` is OLRC's zero-padded file-naming form (`05`,
            # `18a`), which happens to sort correctly as a string below title 100
            # — and is published in the inventory's own order anyway, so it is
            # left exactly as the source gave it.
            titles_affected=tuple(release.titles_affected or ()),
            # `ingested_titles` is the *unpadded* form (`5`, `5a`) and does not:
            # sorting it as a string is the same bug `list_titles` had.
            ingested_titles=tuple(sorted(ingested_titles or (), key=title_sort_key)),
        )


def _load_finished():
    """The one test for "this (title, release point) is really here": the
    completion marker `load_release` writes last (ADR-0014). Every query that
    decides what release point to *serve* a title from carries it; a row without
    it is a load in progress or a load that died, and either way its sections are
    not all there (ADR-0082)."""
    return TitleVersion.sections_loaded.is_not(None)


def _node_entry(node: StructureNode) -> TocEntry:
    return TocEntry(
        identifier=node.identifier,
        level=node.level,
        num=node.num,
        heading=node.heading,
        status=node.status,
    )


def _padded(title_num: str) -> str:
    """`titles_affected` holds OLRC's file-naming form (`05`, `18a`)."""
    match = re.match(r"^(\d+)([aA]?)$", title_num.strip())
    if not match:
        return title_num
    return f"{int(match.group(1)):02d}{match.group(2).lower()}"
