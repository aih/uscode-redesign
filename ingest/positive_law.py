"""Whether each title is enacted as positive law, read from its newest loaded file.

USLM 1.x writes `<property role="is-positive-law">yes</property>` in a title's
`<meta>`; `Uslm1Parser.parse_meta` reads it as `DocumentMeta.is_positive_law`.
`load_release` sets `Title.is_positive_law` from the file it loads when that
file is the title's newest. Before that, the flag was written only when the
`titles` row was created, from the first file loaded for the title.

`python -m ingest positive-law` reads the flag again from the `<meta>` of each
title's newest loaded file under `data/releases` and writes the titles whose
stored flag differs. A title whose file is not on disk, or whose file states no
flag (USLM 2.x), is reported and left as stored.
"""

from __future__ import annotations

import io
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.orm import Session

from db.models import Title
from ingest.download import DOWNLOAD_DIR, zip_target
from ingest.headings import newest_file_loads
from ingest.load_all import _file_form
from ingest.parser import parser_for

META_BYTES = 256 * 1024
"""How much of a title's XML is read to reach the end of its `<meta>`, which
sits in the first few hundred bytes of every file OLRC publishes."""

OnEvent = Callable[[str], None] | None


@dataclass
class PositiveLawStats:
    titles_read: int = 0
    changed: list[tuple[str, bool, bool]] = field(default_factory=list)
    """(title number, stored flag, flag read now) for each title that differs."""
    without_file: list[str] = field(default_factory=list)
    without_flag: list[str] = field(default_factory=list)


def read_flag(zip_path: Path) -> bool | None:
    """The positive-law flag in the `<meta>` of the one XML file in `zip_path`."""
    with zipfile.ZipFile(zip_path) as archive:
        members = [n for n in archive.namelist() if n.lower().endswith(".xml")]
        if len(members) != 1:
            raise ValueError(f"{zip_path}: expected one .xml member, found {members}")
        with archive.open(members[0]) as handle:
            head = io.BytesIO(handle.read(META_BYTES))
    return parser_for(head).parse_meta(head).is_positive_law


def run(
    session: Session,
    *,
    dry_run: bool = False,
    releases_dir: Path = DOWNLOAD_DIR,
    on_event: OnEvent = None,
) -> PositiveLawStats:
    say = on_event or (lambda _line: None)
    stats = PositiveLawStats()
    for load in newest_file_loads(session):
        label = f"{load.title_num}@{load.release_label}"
        zip_path = zip_target(
            load.release_label, _file_form(load.title_num), dest_dir=releases_dir
        )
        if not zip_path.exists():
            stats.without_file.append(label)
            continue
        flag = read_flag(zip_path)
        stats.titles_read += 1
        if flag is None:
            stats.without_flag.append(label)
            continue
        title = session.get(Title, load.title_id)
        assert title is not None
        if title.is_positive_law != flag:
            stats.changed.append((title.num, title.is_positive_law, flag))
            say(f"title {title.num}: {title.is_positive_law} -> {flag} ({label})")
            if not dry_run:
                title.is_positive_law = flag
    if not dry_run:
        session.commit()
    if stats.without_file:
        say("no file on disk, left as stored: " + ", ".join(stats.without_file))
    if stats.without_flag:
        say("file states no flag, left as stored: " + ", ".join(stats.without_flag))
    return stats
