"""How many Acts have amended each section of the Code, read from its source credit.

A source credit cites the Act a section came from, then each Act that has
amended it, in order, with a semicolon between them:

    (June 25, 1938, ch. 676, § 6, 52 Stat. 1062; June 26, 1940, ch. 432,
    § 3(e), (f), 54 Stat. 615; … Pub. L. 114–187, title IV, § 404, June 30,
    2016, 130 Stat. 586.)

For each section that has a credit this counts

  * **amending Acts**: the Acts the credit cites other than the Acts the
    section came from, each once. The section came from the first Act of the
    first citation and from each further Act of that citation that follows
    "as added" or does not follow "amended": the Act after "as added" or
    "as added and amended", a second Act after "and", an Act after
    "formerly". An Act is a Public Law, an Act cited by its date and chapter,
    a joint resolution cited by its number, or the Revised Statutes.
  * **other instruments**: the reorganization plans, executive orders,
    proclamations and resolutions of one House the credit cites after its
    first citation.
  * **changes noted**: the paragraphs of the section's Amendments notes.

and gives the year the section was enacted or added and the year of the last
citation after that. No model reads anything; a run over the same files
writes the same bytes.

    uv run python scripts/amendment_counts.py
    uv run python scripts/amendment_counts.py PATH… [--csv OUT] [--json OUT] [--layers DIR] [--top N]

With no path it reads the committed fixtures and writes
docs/verification/amendment-counts.json. A path is a title's XML file or a zip
of them, such as a release point's `xml_uscAll@119-154.zip`. `--csv` writes one
row per section with a credit, most amended first. `--layers` names a layer
store such as provenance/store and adds two columns: the set that holds a
sources layer for this version of the section, and the number of amending Acts
that layer finds words of in the text.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ingest.parser import parser_for  # noqa: E402
from ingest.records import Apparatus, Reference  # noqa: E402
from provenance.collect import citation_of, law_of, source_id  # noqa: E402

OUT = ROOT / "docs" / "verification" / "amendment-counts.json"

#: The slice is USLM 1.x and every unit test's fixture; Title 1 is the small
#: USLM 2.x sample.
FIXTURES = ["tests/fixtures/usc16_slice.xml", "samples/uslm2/USLM2/usc01.xml"]

_DATE = re.compile(
    r"(?:Jan\.|Feb\.|Mar\.|Apr\.|May|June|July|Aug\.|Sept\.|Oct\.|Nov\.|Dec\.) \d{1,2}, (\d{4})"
)
#: A Public Law the credit prints as words with no reference (`Pub. L. 89– 554`).
_PUBLIC_LAW = re.compile(r"Pub\. L\. (\d+)[–-] ?(\d+)")
_REVISED_STATUTES = re.compile(r"R\.S\. §")
#: The year the Revised Statutes were enacted (June 22, 1874).
REVISED_STATUTES_YEAR = 1874
#: A joint resolution cited by its number: `May 28, 1908, No. 30`,
#: `Nov. 12, 1903, P. Res. No. 1`, `Joint Res. No. 9, Jan. 27, 1894`.
_RESOLUTION = re.compile(
    rf"Joint Res\. No\. (?P<lead>\d+), (?P<after>{_DATE.pattern})"
    rf"|(?P<before>{_DATE.pattern}), (?:P\. Res\. )?No\. (?P<tail>\d+)"
)
_LEAD_WORD = re.compile(r"^(?:amended|renumbered) ")
_TITLE = re.compile(r"^/us/usc/t(\d+)([a-z]?)/", re.IGNORECASE)

ACT = "act"
OTHER = "other"


@dataclass(frozen=True)
class Cited:
    """One Act or instrument a credit cites."""

    id: str
    """`pl-87-30`, `act-1938-06-25-ch676`, `rs`, `res-1908-05-28-no30`, or an
    instrument's name as printed (`1946 Reorg. Plan No. 3`)."""

    kind: str
    """`act` or `other`."""

    year: int | None

    origin: bool
    """Whether the section came from it."""

    adds: bool = False
    """Whether the credit's first citation introduces it with "as added"."""


@dataclass(frozen=True)
class Count:
    """What a source credit says of a section's amendments."""

    citations: int
    """The credit's citations, the parts a semicolon separates."""

    enacted: int | None
    """The year the section was enacted or added."""

    acts: tuple[str, ...]
    """The amending Acts, each once, in the credit's order."""

    other: tuple[str, ...]
    """The other instruments after the first citation, each once."""

    last: int | None
    """The year of the last amending Act or other instrument."""


def citations(credit: str) -> list[tuple[int, int]]:
    """Where each citation of a credit starts and ends: the text inside the
    credit's parentheses, cut at each semicolon outside square brackets."""
    start = 1 if credit.startswith("(") else 0
    end = len(credit)
    close = credit.rfind(")")
    if start and close > start and not any(ch.isalnum() for ch in credit[close:]):
        end = close
    found = []
    depth = 0
    for at in range(start, end):
        ch = credit[at]
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth = max(0, depth - 1)
        elif ch == ";" and depth == 0:
            found.append((start, at))
            start = at + 1
    found.append((start, end))
    return [(a, b) for a, b in found if credit[a:b].strip(" .")]


def _year(words: str) -> int | None:
    match = _DATE.search(words)
    return int(match.group(1)) if match else None


def cited(credit: str, refs: Sequence[Reference]) -> tuple[int, tuple[Cited, ...]]:
    """The number of a credit's citations, and each Act and instrument it
    cites, in order. An Act cited in two citations is listed twice."""
    placed: list[tuple[str, int, int]] = []
    at = 0
    for ref in refs:
        law = law_of(ref.href)
        start = credit.find(ref.text, at)
        if start < 0:
            continue
        at = start + len(ref.text)
        if law:
            placed.append((law.lower(), start, at))
    spans = citations(credit)
    found: list[Cited] = []
    for index, (start, end) in enumerate(spans):
        first = index == 0
        laws: list[tuple[str, int, int]] = []
        for law, a, b in placed:
            if start <= a < end and law not in (held[0] for held in laws):
                laws.append((law, a, b))
        before = start
        for n, (law, a, b) in enumerate(laws):
            between = credit[before:a]
            until = laws[n + 1][1] if n + 1 < len(laws) else end
            year = int(law[8:12]) if law.startswith("/us/act/") else _year(credit[b:until])
            adds = n > 0 and "added" in between
            origin = first and (n == 0 or adds or "amended" not in between)
            found.append(Cited(source_id(law), ACT, year, origin, adds=adds))
            before = b
        if laws:
            continue
        words = _LEAD_WORD.sub("", credit[start:end].strip())
        public_law = _PUBLIC_LAW.search(words)
        resolution = _RESOLUTION.search(words)
        if public_law:
            identifier = f"pl-{public_law.group(1)}-{public_law.group(2)}"
            found.append(Cited(identifier, ACT, _year(words[public_law.end() :]), first))
        elif _REVISED_STATUTES.match(words):
            found.append(Cited("rs", ACT, REVISED_STATUTES_YEAR, first))
        elif resolution:
            number = resolution.group("lead") or resolution.group("tail")
            said = resolution.group("after") or resolution.group("before")
            found.append(Cited(f"res-{said}-no{number}", ACT, _year(said), first))
        else:
            found.append(Cited(words.split(",")[0].strip(), OTHER, _year(words), first))
    return len(spans), tuple(found)


def count(credit: str, refs: Sequence[Reference]) -> Count:
    """A credit's amending Acts and other instruments, with the two years."""
    number, found = cited(credit, refs)
    origin = [item for item in found if item.origin]
    came_from = {item.id for item in origin}
    after = [item for item in found if not item.origin and item.id not in came_from]
    added = next((item for item in origin if item.adds), None)
    enacted = (added or origin[0]).year if origin else None
    if enacted is None and origin:
        enacted = next((item.year for item in origin if item.year), None)
    years = [item.year for item in after if item.year]
    return Count(
        citations=number,
        enacted=enacted,
        acts=tuple(dict.fromkeys(item.id for item in after if item.kind == ACT)),
        other=tuple(dict.fromkeys(item.id for item in after if item.kind == OTHER)),
        last=max(years) if years else None,
    )


def changes_noted(apparatus: Apparatus) -> int:
    """The paragraphs of a section's Amendments notes."""
    return sum(len(note.paragraphs) for note in apparatus.notes if note.topic == "amendments")


# ------------------------------------------------------------------ the files


def sources(paths: Sequence[Path]) -> Iterator[tuple[str, IO[bytes]]]:
    """Each title file among `paths`, by name, as a stream. A zip gives its
    `.xml` members in the zip's order."""
    for path in paths:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    if member.filename.lower().endswith(".xml"):
                        yield f"{path.name}:{member.filename}", io.BytesIO(archive.read(member))
        else:
            with path.open("rb") as handle:
                yield _shown(path), handle


def _shown(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return path.name


def layers_in(store: Path) -> dict[str, tuple[str, Path]]:
    """Content hash → (set, layer file) for the sources layers a store holds.
    Where two sets hold one version of a section, the set that sorts last
    supplies it, as `storage/layers.py` has it."""
    held: dict[str, tuple[str, Path]] = {}
    for manifest in sorted((store / "sets").glob("*/manifest.json.gz")):
        with gzip.open(manifest, "rt", encoding="utf-8") as handle:
            listed = json.load(handle)
        for member in listed["members"]:
            if member["layer"] == "sources":
                held[member["content_hash"]] = (listed["id"], store / member["key"])
    return held


def acts_in_text(layer: Path) -> int:
    """The amending Acts a sources layer finds words of in the section's text."""
    with gzip.open(layer, "rt", encoding="utf-8") as handle:
        spans = json.load(handle)["spans"]
    return len({span["s"] for span in spans if span["k"] == "amendment"})


def rows_of(name: str, stream: IO[bytes], layers: dict[str, tuple[str, Path]] | None) -> dict[str, Any]:
    """One title file: its release point, its sections, and a row for each
    section with a credit."""
    parser = parser_for(stream)
    release = parser.parse_meta(stream).release_label
    rows: list[dict[str, Any]] = []
    sections = 0
    for record in parser.iter_sections(stream):
        sections += 1
        apparatus = parser.apparatus(record.xml)
        if not apparatus.credit:
            continue
        title = _TITLE.match(record.identifier)
        found = count(apparatus.credit, apparatus.credit_refs)
        row: dict[str, Any] = {
            "citation": citation_of(record.identifier, title.group(1) if title else "", record.num),
            "identifier": record.identifier,
            "heading": record.heading or "",
            "status": record.status or "",
            "enacted": found.enacted,
            "amending_acts": len(found.acts),
            "other_instruments": len(found.other),
            "last_amended": found.last,
            "changes_noted": changes_noted(apparatus),
        }
        if layers is not None:
            content_hash = hashlib.sha256(record.content_key.encode("utf-8")).hexdigest()
            held = layers.get(content_hash)
            row["layer"] = held[0] if held else ""
            row["acts_in_text"] = acts_in_text(held[1]) if held else None
        row["_citations"] = found.citations
        rows.append(row)
    return {"file": name, "release_point": release, "sections": sections, "rows": rows}


def _title_key(identifier: str) -> tuple[int, str]:
    match = _TITLE.match(identifier)
    return (int(match.group(1)), match.group(2).lower()) if match else (0, "")


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if not key.startswith("_")}


def ranked(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every row, most amending Acts first; sections with the same number
    stay in the order of the Code."""
    rows = [(row, n) for n, row in enumerate(row for entry in files for row in entry["rows"])]
    rows.sort(key=lambda held: (-held[0]["amending_acts"], _title_key(held[0]["identifier"]), held[1]))
    return [row for row, _ in rows]


def summary(files: list[dict[str, Any]], top: int) -> dict[str, Any]:
    rows = ranked(files)
    titles: dict[tuple[int, str], dict[str, Any]] = {}
    for row in rows:
        key = _title_key(row["identifier"])
        entry = titles.setdefault(
            key,
            {"title": f"{key[0]}{key[1]}", "with_source_credit": 0, "amended": 0, "amending_acts": 0, "most": None},
        )
        entry["with_source_credit"] += 1
        entry["amended"] += 1 if row["amending_acts"] else 0
        entry["amending_acts"] += row["amending_acts"]
        if entry["most"] is None:
            entry["most"] = {"citation": row["citation"], "amending_acts": row["amending_acts"]}
    spread = Counter(row["amending_acts"] for row in rows)
    return {
        "generated_by": "scripts/amendment_counts.py",
        "counts": {
            "amending_acts": "the Acts a section's source credit cites other than the Acts the section came from, each once",
            "other_instruments": "the reorganization plans, executive orders, proclamations and resolutions of one House the credit cites after its first citation",
            "changes_noted": "the paragraphs of the section's Amendments notes",
        },
        "files": [
            {
                "file": entry["file"],
                "release_point": entry["release_point"],
                "sections": entry["sections"],
                "with_source_credit": len(entry["rows"]),
            }
            for entry in files
        ],
        "sections": sum(entry["sections"] for entry in files),
        "with_source_credit": len(rows),
        "amended": sum(1 for row in rows if row["amending_acts"]),
        "citations": sum(row["_citations"] for row in rows),
        "amending_acts": sum(row["amending_acts"] for row in rows),
        "other_instruments": sum(row["other_instruments"] for row in rows),
        "changes_noted": sum(row["changes_noted"] for row in rows),
        "sections_by_amending_acts": {str(number): spread[number] for number in sorted(spread)},
        "titles": [titles[key] for key in sorted(titles)],
        "most_amended": [_public(row) for row in rows[:top]],
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=False, indent=1) + "\n"


def write_csv(rows: list[dict[str, Any]], out: Path) -> None:
    columns = list(_public(rows[0])) if rows else []
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: "" if value is None else value for key, value in _public(row).items()})


def build(paths: Sequence[Path], layers: Path | None = None, *, quiet: bool = True) -> list[dict[str, Any]]:
    held = layers_in(layers) if layers else None
    files = []
    for name, stream in sources(paths):
        entry = rows_of(name, stream, held)
        files.append(entry)
        if not quiet:
            print(f"{name}: {entry['sections']} sections, {len(entry['rows'])} with a credit", file=sys.stderr)
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("paths", nargs="*", type=Path, help="title XML files, or zips of them")
    parser.add_argument("--csv", type=Path, help="write one row per section with a credit")
    parser.add_argument("--json", type=Path, help="write the summary here")
    parser.add_argument("--layers", type=Path, help="a layer store, such as provenance/store")
    parser.add_argument("--top", type=int, default=25, help="sections in the summary's list (default 25)")
    args = parser.parse_args()

    paths = args.paths or [ROOT / relative for relative in FIXTURES]
    files = build(paths, args.layers, quiet=False)
    report = summary(files, args.top)
    out = args.json or (None if args.paths else OUT)
    if out:
        out.write_text(render(report), encoding="utf-8")
    if args.csv:
        write_csv(ranked(files), args.csv)
    print(
        f"{report['sections']} sections, {report['with_source_credit']} with a credit, "
        f"{report['amended']} amended, {report['amending_acts']} amending Acts"
    )
    for row in report["most_amended"][:10]:
        print(f"{row['amending_acts']:4d}  {row['citation']}  {row['heading']}")


if __name__ == "__main__":
    main()
