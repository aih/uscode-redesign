"""Step 5, refresh: a section's layer on the version the site serves now (ADR-0141).

A layer lies over one version of a section, and the site lists it for that
version alone. A release point that gives the section a newer version leaves
the section without a layer. This step finds those sections, and the sections
a release point added to a title that has layers, and settles each:

    carried   the newer version has the material the layer's version has, and
              the layer is written for it with its `content_hash` and `release`
    waiting   the material differs, or the section is new: it is listed in a
              set to be built
    held      a set this step listed the version in was built and the section
              did not pass

`survey` reads the site's coverage of its layers (`/api/v1/layers/sources/
coverage`) and judges each row against the store in the checkout. `settle`
reads each such section at its two versions. `write` writes the carried layers
as published sets under the store and the waiting sections as descriptors.
No model is called here: `python -m provenance refresh --build` builds the
waiting sets with the steps `run` has.
"""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from provenance import layer as layer_format
from provenance import parts, publish
from provenance.collect import CODE_API, CollectError, Reading, citation_of, read
from provenance.http import Fetcher, quote

#: The words of text over which a section is asked in parts, and the most
#: words one part holds (ADR-0132).
LONG_WORDS = 12_000
PARTS = 6_000

#: The rows asked of the coverage route in one request, the most it gives.
PAGE = 2_000

#: The most sections `--build` builds without being told to build whatever waits.
BUILD_LIMIT = 25

_TITLE = re.compile(r"^/us/usc/t(\d+a?)/")

#: What a difference in each member of a reading's material is called.
_WHY = {
    "identifier": "heading",
    "title": "heading",
    "num": "heading",
    "heading": "heading",
    "text": "text",
    "number": "text",
    "blocks": "text",
    "segments": "text",
    "footnotes": "footnotes",
    "credit": "credit",
    "credit_refs": "credit",
    "notes": "notes",
}

NEW = "new"
NOT_SERVED = "earlier-version-not-served"


class RefreshError(RuntimeError):
    pass


def title_of(identifier: str) -> str | None:
    """`/us/usc/t18a/pl/96/456/s1` → `18a`."""
    match = _TITLE.match(identifier)
    return match.group(1) if match else None


def slug(identifier: str) -> str:
    return identifier.removeprefix("/us/usc/").replace("/", "-").replace("–", "-")


# ---------------------------------------------------------------- the store


@dataclass(frozen=True)
class Member:
    """A layer a published set of the store holds."""

    set_id: str
    identifier: str
    citation: str
    content_hash: str
    release: str
    key: str
    sha256: str


class Holdings:
    """The sets a checkout publishes from its store, and the descriptors this
    step wrote there."""

    def __init__(self, store: Path, sets: Path) -> None:
        self.store = store
        self.sets = sets
        self.descriptors: dict[str, dict[str, Any]] = {}
        self.members: dict[str, list[Member]] = {}
        self._versions: set[tuple[str, str]] = set()
        for path in sorted(sets.glob("*.json")):
            described = json.loads(path.read_text(encoding="utf-8"))
            set_id = described.get("id")
            if not isinstance(set_id, str):
                continue
            self.descriptors[set_id] = described
            if "published" in described and (store / publish.manifest_key(set_id)).exists():
                self.add(set_id)

    def add(self, set_id: str) -> None:
        """Count the members of a set the store holds."""
        for member in publish.read_manifest(self.store, set_id)["members"]:
            if member["layer"] != layer_format.LAYER:
                continue
            held = Member(
                set_id,
                member["identifier"],
                member["citation"],
                member["content_hash"],
                member["release"],
                member["key"],
                member["sha256"],
            )
            self.members.setdefault(held.identifier, []).append(held)
            self._versions.add((held.identifier, held.content_hash))

    def has(self, identifier: str, content_hash: str) -> bool:
        return (identifier, content_hash) in self._versions

    def titles(self) -> set[str]:
        return {title for title in map(title_of, self.members) if title}

    def releases(self, title: str) -> set[str]:
        """The release points the title's layers were built at."""
        return {
            member.release
            for identifier, members in self.members.items()
            if title_of(identifier) == title
            for member in members
        }

    def layer(self, member: Member) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads(gzip.decompress((self.store / member.key).read_bytes()))
        return loaded

    def waiting(self, title: str | None = None) -> list[dict[str, Any]]:
        """The sets this step listed to be built, of one title or of all, that
        no build has been run for."""
        return [
            described
            for described in self.descriptors.values()
            if _to_build(described)
            and not _built(described)
            and (title is None or described["refresh"].get("title") == title)
        ]

    def tried(self, identifier: str, content_hash: str) -> str | None:
        """The set of this step that was built with this version of the section listed in it."""
        for set_id in sorted(self.descriptors, reverse=True):
            described = self.descriptors[set_id]
            if not _to_build(described) or not _built(described):
                continue
            if described["refresh"]["sections"].get(identifier, {}).get("content_hash") == content_hash:
                return set_id
        return None

    def free(self, base: str) -> str:
        """`base`, or `base-2`, `base-3`, …: the first that no descriptor has."""
        candidate, number = base, 1
        while candidate in self.descriptors:
            number += 1
            candidate = f"{base}-{number}"
        return candidate


def _to_build(described: dict[str, Any]) -> bool:
    step = described.get("refresh")
    return isinstance(step, dict) and isinstance(step.get("sections"), dict)


def _built(described: dict[str, Any]) -> bool:
    return "published" in described or bool(described.get("refresh", {}).get("built"))


# ----------------------------------------------------------------- the site


class Site:
    """The Code site's release points and the coverage of its layers."""

    def __init__(self, fetcher: Fetcher, api: str = CODE_API) -> None:
        self.fetcher = fetcher
        self.api = api.rstrip("/")

    def _get(self, path: str, query: str = "") -> Any:
        url = quote(self.api, path) + query
        answer = self.fetcher.get(url)
        if answer.status != 200 or answer.body is None:
            raise RefreshError(f"{url}: the Code site answered {answer.status}")
        return answer.body

    def seqs(self) -> dict[str, int]:
        """Each release point's place in the order the source lists them."""
        return {listed["label"]: int(listed["seq"]) for listed in self._get("/releases")}

    def titles(self) -> list[dict[str, Any]]:
        """A row for each title: its newest loaded release point, and how
        many of its sections in force have a live layer, have one for another
        version, and have none."""
        path = f"/layers/{layer_format.LAYER}/coverage"
        answer = self.fetcher.get(quote(self.api, path))
        if answer.status == 404:
            raise RefreshError(
                f"{quote(self.api, path)}: the Code site answered 404. It has no live set of "
                f"{layer_format.LAYER} layers, or does not serve their coverage (ADR-0140)"
            )
        listed: list[dict[str, Any]] = self._get(path)["titles"]
        return listed

    def without(self, title: str) -> tuple[str, list[dict[str, Any]]]:
        """(the title's release point, its sections in force that have no
        live layer for the version the site serves)."""
        rows: list[dict[str, Any]] = []
        label = ""
        while True:
            page = self._get(
                f"/layers/{layer_format.LAYER}/coverage/{title}",
                f"?state=without&limit={PAGE}&offset={len(rows)}",
            )
            label = page["release"]["label"]
            rows += page["rows"]
            if not page["rows"] or len(rows) >= int(page["total"]):
                return label, rows


# --------------------------------------------------------------- the survey


@dataclass
class Found:
    """What one title has to settle."""

    title: str
    release: str
    lapsed: list[tuple[dict[str, Any], list[Member]]] = field(default_factory=list)
    """A row, and the layers the store holds for earlier versions of its section, newest first."""

    new: list[dict[str, Any]] = field(default_factory=list)
    held: list[tuple[dict[str, Any], str]] = field(default_factory=list)
    """A row, and the set that was built with this version and did not pass it."""


def survey(site: Site, holdings: Holdings, titles: list[str] | None = None) -> list[Found]:
    """Each title the store has layers of, with its sections in force that
    have no layer in the store for the version the site serves.

    A section with a layer for an earlier version is lapsed. A section with
    none is new where the corpus first holds it at a release point later than
    one the title has a layer built at. Any other section without a layer was
    left out when its title was built, and is not listed."""
    seqs = site.seqs()
    built = holdings.titles()
    found: list[Found] = []
    for listed in site.titles():
        title = str(listed["title"])
        if title not in built or (titles and title not in titles):
            continue
        result = Found(title, str(listed["release"]))
        found.append(result)
        if not int(listed["lapsed"]) and not int(listed["none"]):
            continue
        result.release, rows = site.without(title)
        at = seqs.get(result.release, -1)
        first_build = min((seqs.get(release, -1) for release in holdings.releases(title)), default=-1)
        for row in rows:
            identifier, content_hash = row["identifier"], row["content_hash"]
            if holdings.has(identifier, content_hash):
                continue  # the store is ahead of what the site has live
            tried = holdings.tried(identifier, content_hash)
            if tried:
                result.held.append((row, tried))
                continue
            members = holdings.members.get(identifier, [])
            if members:
                earlier = sorted(
                    (member for member in members if seqs.get(member.release, -1) <= at),
                    key=lambda member: (seqs.get(member.release, -1), member.set_id),
                    reverse=True,
                )
                if earlier:
                    result.lapsed.append((row, earlier))
                continue
            first = row.get("first_release")
            if first and first in seqs and seqs[first] > first_build:
                result.new.append(row)
    return found


# ------------------------------------------------------------------ a carry


def carry(layer: dict[str, Any], earlier: Reading, now: Reading) -> dict[str, Any] | list[str]:
    """`layer`, built on `earlier`, as the layer of `now`; or what differs
    between the two versions, as a list of `text`, `footnotes`, `heading`,
    `credit` and `notes`.

    The two have the same layer where they have the same material: the same
    request would be sent for each but for the line that names the release
    point, and the same answer laid over the same text."""
    before, after = earlier.material(), now.material()
    differs = set()
    for key in before:
        if before[key] == after[key]:
            continue
        # A footnote with the words it had, at another place in the text.
        moved = key == "footnotes" and [note[:2] for note in before[key]] == [note[:2] for note in after[key]]
        differs.add("text" if moved else _WHY[key])
    if differs:
        return sorted(differs)
    carried = {**layer, "content_hash": now.content_hash, "release": now.release}
    problems = layer_format.validate(carried, now.section.text)
    if problems:
        return ["text"]
    return carried


@dataclass(frozen=True)
class Carried:
    identifier: str
    citation: str
    layer: dict[str, Any]
    source: Member


@dataclass(frozen=True)
class Waiting:
    identifier: str
    citation: str
    content_hash: str
    why: str
    words: int


@dataclass
class Settled:
    """One title's sections after each was read."""

    title: str
    release: str
    carried: list[Carried] = field(default_factory=list)
    waiting: list[Waiting] = field(default_factory=list)
    held: list[tuple[str, str]] = field(default_factory=list)
    """(a citation, the set that was built with the version and did not pass it)."""

    skipped: list[tuple[str, str]] = field(default_factory=list)
    """(a citation, why this run does nothing for it): a section with no
    source credit, or one the site did not serve as it listed it."""


def settle(
    found: Found,
    holdings: Holdings,
    fetcher: Fetcher,
    say: Callable[[str], None] = print,
) -> Settled:
    """Read each lapsed section at the version the site serves and at the
    version of its newest layer, and each new section, and say which are
    carried and which wait to be built."""
    settled = Settled(found.title, found.release)
    for row, tried in found.held:
        settled.held.append((_citation(row, found.title), tried))

    for row, members in found.lapsed:
        citation = _citation(row, found.title)
        now = _read(row, fetcher, settled, citation)
        if now is None:
            continue
        why = [NOT_SERVED]
        for member in members:
            try:
                earlier = read(row["identifier"], fetcher, release=member.release)
            except CollectError:
                continue
            if earlier.content_hash != member.content_hash:
                continue
            result = carry(holdings.layer(member), earlier, now)
            if isinstance(result, dict):
                settled.carried.append(Carried(now.identifier, now.citation, result, member))
                break
            if why == [NOT_SERVED]:
                why = result
        else:
            settled.waiting.append(
                Waiting(now.identifier, now.citation, now.content_hash, "+".join(why), parts.words(now))
            )

    for row in found.new:
        citation = _citation(row, found.title)
        now = _read(row, fetcher, settled, citation)
        if now is None:
            continue
        if not now.apparatus.credit.strip():
            settled.skipped.append((citation, "it has no source credit"))
            continue
        settled.waiting.append(Waiting(now.identifier, now.citation, now.content_hash, NEW, parts.words(now)))

    say(
        f"title {found.title} at {found.release}: {len(settled.carried)} carried, "
        f"{len(settled.waiting)} to build, {len(settled.held)} held"
        + (f", {len(settled.skipped)} left" if settled.skipped else "")
    )
    return settled


def _citation(row: dict[str, Any], title: str) -> str:
    return citation_of(row["identifier"], title, row.get("num"))


def _read(row: dict[str, Any], fetcher: Fetcher, settled: Settled, citation: str) -> Reading | None:
    try:
        now = read(row["identifier"], fetcher)
    except CollectError as error:
        settled.skipped.append((citation, str(error)))
        return None
    if now.content_hash != row["content_hash"]:
        settled.skipped.append((citation, "the site served another version than it listed"))
        return None
    return now


# ---------------------------------------------------------------- the files


def write(settled: list[Settled], holdings: Holdings, *, checked: list[str]) -> dict[str, Any]:
    """Write each title's carried layers as a published set under the store,
    and its waiting sections as descriptors of sets to be built, in place of
    the descriptors of that kind the title had. Returns the summary of the
    run. `checked` is every title the survey looked at: a title with nothing
    waiting loses the unbuilt descriptors this step wrote for it."""
    summary = summarize(settled, checked)
    by_title = {entry["title"]: entry for entry in summary["titles"]}
    for title in checked:
        for described in holdings.waiting(title):
            (holdings.sets / f"{described['id']}.json").unlink(missing_ok=True)
            del holdings.descriptors[described["id"]]
    for result in settled:
        entry = by_title.get(result.title)
        if entry is None:
            continue
        if result.carried:
            set_id = holdings.free(f"t{result.title}-r{result.release}")
            _write_carried(holdings, set_id, result)
            entry["carried_set"] = set_id
        whole = [waiting for waiting in result.waiting if waiting.words <= LONG_WORDS]
        long = [waiting for waiting in result.waiting if waiting.words > LONG_WORDS]
        for kind, listed in (("new", whole), ("new-long", long)):
            if not listed:
                continue
            set_id = holdings.free(f"t{result.title}-r{result.release}-{kind}")
            _write_waiting(holdings, set_id, result, listed, in_parts=kind == "new-long")
            entry["waiting_sets"].append(set_id)
    return summary


def _write_carried(holdings: Holdings, set_id: str, result: Settled) -> None:
    carried = sorted(result.carried, key=lambda one: one.identifier)
    report = {
        "set": set_id,
        "method": "carried",
        "release": result.release,
        "sections": len(carried),
        "passed": len(carried),
        "held": 0,
        "by_section": {
            slug(one.identifier): {
                "section": one.citation,
                "status": "passed",
                "carried_from": {
                    "set": one.source.set_id,
                    "release": one.source.release,
                    "content_hash": one.source.content_hash,
                    "version": one.source.sha256[:16],
                },
                "spans": len(one.layer["spans"]),
            }
            for one in carried
        },
    }
    count = len(carried)
    title = (
        f"Title {result.title}: the {count} section{'s' if count != 1 else ''} whose version at "
        f"{result.release} takes the layer of the version before"
    )
    record = publish.write_set(holdings.store, set_id, title, [one.layer for one in carried], report)
    described = {
        "id": set_id,
        "title": title,
        "sections": [one.identifier for one in carried],
        "refresh": {"title": result.title, "release": result.release, "carried": True},
        "published": record,
    }
    _write_descriptor(holdings, described)
    holdings.add(set_id)


def _write_waiting(holdings: Holdings, set_id: str, result: Settled, listed: list[Waiting], *, in_parts: bool) -> None:
    listed = sorted(listed, key=lambda one: one.identifier)
    count = len(listed)
    title = (
        f"Title {result.title}: the {count} section{'s' if count != 1 else ''} to build at {result.release}, "
        "changed or new there" + (", asked in parts" if in_parts else "")
    )
    described: dict[str, Any] = {"id": set_id, "title": title}
    if in_parts:
        described["parts"] = PARTS
    described["sections"] = [one.identifier for one in listed]
    described["refresh"] = {
        "title": result.title,
        "release": result.release,
        "sections": {one.identifier: {"content_hash": one.content_hash, "why": one.why} for one in listed},
    }
    _write_descriptor(holdings, described)


def _write_descriptor(holdings: Holdings, described: dict[str, Any]) -> None:
    path = holdings.sets / f"{described['id']}.json"
    path.write_text(json.dumps(described, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    holdings.descriptors[described["id"]] = described


def mark_built(
    holdings: Holdings,
    set_id: str,
    *,
    on: str,
    passed: int,
    held: list[str],
    published: dict[str, Any] | None = None,
) -> None:
    """Record in a set's descriptor that a build of it was run: the day, how
    many sections passed, the sections that did not, and what was published.
    A section a built set lists at a version is not listed to be built at
    that version again."""
    described = json.loads((holdings.sets / f"{set_id}.json").read_text(encoding="utf-8"))
    described["refresh"]["built"] = {"on": on, "passed": passed, "held": held}
    if published is not None:
        described["published"] = published
    _write_descriptor(holdings, described)
    if published is not None:
        holdings.add(set_id)


# -------------------------------------------------------------- the summary


def summarize(settled: list[Settled], checked: list[str]) -> dict[str, Any]:
    titles = []
    for result in settled:
        why: dict[str, int] = {}
        for waiting in result.waiting:
            why[waiting.why] = why.get(waiting.why, 0) + 1
        titles.append(
            {
                "title": result.title,
                "release": result.release,
                "carried": len(result.carried),
                "carried_set": None,
                "waiting": [{"section": one.citation, "why": one.why} for one in result.waiting],
                "waiting_why": dict(sorted(why.items())),
                "waiting_sets": [],
                "held": [{"section": citation, "set": set_id} for citation, set_id in result.held],
                "skipped": [{"section": citation, "why": reason} for citation, reason in result.skipped],
            }
        )
    return {
        "checked": checked,
        "carried": sum(entry["carried"] for entry in titles),
        "waiting": sum(len(entry["waiting"]) for entry in titles),
        "held": sum(len(entry["held"]) for entry in titles),
        "titles": [
            entry for entry in titles if entry["carried"] or entry["waiting"] or entry["held"] or entry["skipped"]
        ],
    }


_WHY_WORDS = {
    "text": "the text changed",
    "footnotes": "a footnote changed",
    "heading": "the heading or number changed",
    "credit": "the source credit changed",
    "notes": "a note a request holds changed",
    NEW: "the section is new",
    NOT_SERVED: "the site does not serve the version its layer was built on",
}


def _sections(count: int) -> str:
    return f"{count} section{'' if count == 1 else 's'}"


def _was_built(built: dict[str, Any]) -> str:
    return (
        f"`{built['set']}` was built: {built['passed']} of {_sections(built['sections'])} passed"
        + (f", billed ${built['dollars']:.2f}" if built.get("dollars") else "")
        + (f"; held: {', '.join(built['held'])}" if built.get("held") else "")
        + "."
    )


def describe(summary: dict[str, Any]) -> str:
    """The summary of a run as Markdown, for the pull request that carries it.

    The first line counts what waits and what is held after the builds the
    summary records: a section a build passed is neither."""
    built = {entry["set"]: entry for entry in summary.get("built", [])}
    carried = summary["carried"]
    waiting = max(0, summary["waiting"] - sum(entry["sections"] for entry in built.values()))
    held = summary["held"] + sum(len(entry["held"]) for entry in built.values())
    lines = [
        f"{_sections(carried)} {'takes' if carried == 1 else 'take'} the layer of the version before, "
        f"{waiting} {'waits' if waiting == 1 else 'wait'} to be built, "
        f"and {held} {'is' if held == 1 else 'are'} held.",
        "",
    ]
    said = set()
    for entry in summary["titles"]:
        lines.append(f"### Title {entry['title']} at {entry['release']}")
        lines.append("")
        if entry["carried"]:
            named = f"`{entry['carried_set']}`: " if entry["carried_set"] else ""
            lines.append(f"- {named}{_sections(entry['carried'])} carried.")
        if entry["waiting"]:
            count = len(entry["waiting"])
            named = " and ".join(f"`{set_id}`" for set_id in entry["waiting_sets"])
            reasons = "; ".join(
                f"{number} where {' and '.join(_WHY_WORDS.get(part, part) for part in why.split('+'))}"
                for why, number in entry["waiting_why"].items()
            )
            lines.append(
                f"- {_sections(count)} changed or {'is' if count == 1 else 'are'} new"
                + (f", listed in {named}" if named else "")
                + f" ({reasons}):"
            )
            lines += [f"  - {one['section']}" for one in entry["waiting"][:40]]
            if count > 40:
                lines.append(f"  - and {count - 40} more, listed in the descriptor")
            for set_id in entry["waiting_sets"]:
                if set_id in built:
                    lines.append(f"- {_was_built(built[set_id])}")
                    said.add(set_id)
        for one in entry["held"]:
            lines.append(f"- {one['section']} is held: `{one['set']}` was built and did not pass it.")
        for one in entry["skipped"]:
            lines.append(f"- {one['section']} is left out: {one['why']}.")
        lines.append("")
    lines += [_was_built(entry) for set_id, entry in built.items() if set_id not in said]
    if summary.get("not_built"):
        lines.append(summary["not_built"])
    return "\n".join(lines).rstrip() + "\n"
