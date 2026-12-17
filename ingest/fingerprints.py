"""`usc-text-v1` fingerprints for stored section versions (ADR-0127).

A load writes each new version's fingerprint with the version. `python -m
ingest fingerprints` fills the versions that have none: the rows stored before
the column existed. It reads the stored XML a window of ids at a time, computes
each fingerprint with `verify-law-doc`, and commits after every window, so an
interrupted run continues where it stopped.

`--recompute` computes every row again. A fingerprint belongs to its profile,
so this is a repair for a row computed wrongly, never a change of rules: a new
profile is a new column.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from sqlalchemy import bindparam, func, select, update
from sqlalchemy.orm import Session

from db.models import Section, SectionVersion, Title
from ingest.records import FINGERPRINT_PROFILE, text_fingerprint_of

WINDOW = 2_000
"""Version ids per window, and per commit."""

FETCH = 50
"""Rows streamed per round trip; a Title 42 fragment can be hundreds of KB."""

OnEvent = Callable[[str], None] | None


@dataclass
class FingerprintStats:
    profile: str = FINGERPRINT_PROFILE
    computed: int = 0
    versions: int = 0
    with_fingerprint: int = 0
    distinct: int = 0

    def as_dict(self) -> dict[str, object]:
        return {
            "profile": self.profile,
            "computed": self.computed,
            "versions": self.versions,
            "with_fingerprint": self.with_fingerprint,
            "without_fingerprint": self.versions - self.with_fingerprint,
            "distinct_fingerprints": self.distinct,
        }


def _scope(stmt, title: str | None):  # type: ignore[no-untyped-def]
    if title is None:
        return stmt
    return (
        stmt.join(Section, Section.id == SectionVersion.section_id)
        .join(Title, Title.id == Section.title_id)
        .where(Title.num == title)
    )


def run(
    session: Session,
    *,
    title: str | None = None,
    recompute: bool = False,
    on_event: OnEvent = None,
) -> FingerprintStats:
    """Fill (or with `recompute`, rewrite) `text_fingerprint`, then count."""
    stats = FingerprintStats()
    after = 0
    table = SectionVersion.__table__
    while True:
        ids_stmt = select(SectionVersion.id).where(SectionVersion.id > after)
        if not recompute:
            ids_stmt = ids_stmt.where(SectionVersion.text_fingerprint.is_(None))
        ids = list(
            session.scalars(_scope(ids_stmt, title).order_by(SectionVersion.id).limit(WINDOW))
        )
        if not ids:
            break
        updates: list[dict[str, object]] = []
        rows = session.execute(
            select(SectionVersion.id, SectionVersion.xml)
            .where(SectionVersion.id.in_(ids))
            .execution_options(yield_per=FETCH)
        )
        for row in rows:
            updates.append({"b_id": row.id, "b_fp": text_fingerprint_of(row.xml)})
        session.connection().execute(
            update(table).where(table.c.id == bindparam("b_id")).values(
                text_fingerprint=bindparam("b_fp")
            ),
            updates,
        )
        session.commit()
        stats.computed += len(updates)
        after = ids[-1]
        if on_event is not None:
            on_event(f"fingerprinted {stats.computed:,} versions (through id {after})")

    counts = session.execute(
        _scope(
            select(
                func.count(),
                func.count(SectionVersion.text_fingerprint),
                func.count(func.distinct(SectionVersion.text_fingerprint)),
            ).select_from(SectionVersion),
            title,
        )
    ).one()
    stats.versions, stats.with_fingerprint, stats.distinct = (int(c) for c in counts)
    return stats
