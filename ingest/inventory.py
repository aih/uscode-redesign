"""The release-point inventory: what release points exist, when, and what changed.

This is the seed for `release_points` and the driver for every later ingest.
PLAN §1 calls it "the RP inventory JSON" after `uscreleasepoints.json` from
[dreamproit/loadusc-xcitedb](https://github.com/dreamproit/loadusc-xcitedb); the
shape kept here — `{name, date, titlesAffected, url}` per RP — is deliberately
that one's, so the existing tooling and this project can read each other's files.

Source: two pages of uscode.house.gov, read in one of two markups.

  * **Since 2026-10-12** (ADR-0091) the site is `priorreleasepoints.html`, which
    lists only a window of recent release points (one, on the day it relaunched),
    and `download.html`, the current one. Each release point is a section headed
    `<h3 class="releasepointinformation">Public Law 119-118 (09/30/2026)</h3>`
    with one download row per title; the label comes from the zip links and the
    changed titles from the rows marked `usctitlechanged`, which the prior page
    does not mark. Because the window does not hold the history, a poll merges it
    into the inventory this site already holds (`merge_inventory`).
  * **Before then** the prior page was `download/priorreleasepoints.htm`, one `<li>`
    per release point back to 2013, newest first. Everything structured comes out
    of the link href (`releasepoints/us/pl/119/102not101/usc-rp@119-102not101.htm`
    → label `119-102not101`); the link *text* is prose written by a human and is
    only mined for the currency date and the affected titles. Things the real page does that a
guessed parser would get wrong, all covered by tests:

  * **Page order is the ordering.** Labels don't sort (gotcha 4) and dates tie, but
    the page is strictly newest-to-oldest, so `seq` is assigned from position —
    oldest RP is 0. Verified: no date on the page is later than the one above it.
  * **`u1` update labels** (`118-22u1`) — see `ingest.release_label`.
  * **Duplicate entries.** Three labels are listed twice, and `113-165` carries
    *different* affected titles in its two entries (25 vs 39, 49). Duplicates merge
    and their title lists union; taking the first would silently drop titles.
  * **The current release point is not on this page.** OLRC keeps it as a
    commented-out `<li>` at the top and uncomments it only when the next one
    supersedes it, so this page alone always runs one release point behind.
    The current one is read from <https://uscode.house.gov/download/download.shtml>
    (`parse_current_release_point`) and appended as the newest entry.
  * **Prose drift.** "affecting title 47" (singular), "…, 47, and 50" (Oxford
    "and"), "Pub. L. 116-155 (8/8/2020)" (unpadded date, no "Public Law"),
    "…, and including Public Law 119-1 (January 29, 2025)" (a second date that is
    *not* the currency date — the first `MM/DD/YYYY` wins).
  * **Appendix titles** appear as `18A`, normalized here to `18a` to match the
    `usc18a.xml` / `xml_usc18a@…zip` file naming (CLAUDE.md gotcha 7).
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import ReleasePoint, SourceCheck
from ingest import source_formats
from ingest.maintenance import raise_if_maintenance, raise_if_maintenance_response
from ingest.release_label import parse_label
from ingest.source_formats import SourceFormat, UnrecognisedSourceFormat
from storage.repository import SOURCE_URL

PRIOR_RELEASE_POINTS_URL = SOURCE_URL
"""Defined in `storage.repository` so `/api/v1/status` can name the source
without importing the ingest layer. Re-exported under this name because that is
what the CLI and the tests have always called it."""
SITE_BASE_URL = "https://uscode.house.gov/"
DOWNLOAD_BASE_URL = SITE_BASE_URL + "download/"
"""Where the zips are. Unchanged by the 2026-10-12 relaunch, which moved the pages
that link to them (ADR-0091)."""
CURRENT_RELEASE_POINT_URL = "https://uscode.house.gov/download.html"
"""The page carrying the current release point, which the prior-release-points
page lists only once it has been superseded. `download/download.shtml` before
2026-10-12."""
INVENTORY_PATH = Path("data/uscreleasepoints.json")

USER_AGENT = (
    "uscode-redesign/0.1 (versioned US Code retrieval; "
    "+https://github.com/aih/uscode-redesign)"
)

_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_ENTRY_RE = re.compile(
    r'<li class="releasepoint">\s*<a class="releasepoint" href="([^"]+)"\s*>(.*?)</a>',
    re.DOTALL,
)
_HREF_RE = re.compile(r"releasepoints/us/pl/\d+/[^/]+/usc-rp@(?P<label>[^.]+)\.htm")
_LABEL_HTML_HREF_RE = re.compile(r"^(?:download/)?(?P<label>\d+-[0-9a-z]+)\.html$")
_CURRENT_THROUGH_RE = r"current through Public Law\s+(?:{label}|{law})\s*\((?P<date>[^)]*)\)"
"""`{label}` is the release point's own label; `{law}` is its last law alone, which is
how the description writes a label with excluded laws: `119-162not155` is "current
through Public Law 119-162 (December 12, 2026), except for Public Law 119-155"."""
_CODE_CURRENT_THROUGH_RE = re.compile(
    r"United States Code Online is current through Public Law\s+"
    r"(?P<law>\d+-\d+)\s*\((?P<date>[^)]*)\)",
    re.IGNORECASE,
)
_ITEM_START_RE = re.compile(r'<div class="uscitem')
_CHANGED_ROW_RE = re.compile(r'class="usctitle(?:appendix)?changed"')
_ITEM_ZIP_RE = re.compile(r"xml_usc(?P<num>[0-9][0-9a-zA-Z]*)@")
_DATE_RE = re.compile(r"(?P<month>\d{1,2})/(?P<day>\d{1,2})/(?P<year>\d{4})")
_LONG_DATE_RE = re.compile(
    r"(?P<month>January|February|March|April|May|June|July|August|September|October"
    r"|November|December)\s+(?P<day>\d{1,2}),\s*(?P<year>\d{4})",
    re.IGNORECASE,
)
_MONTHS = {
    name: number
    for number, name in enumerate(
        (
            "january february march april may june july august september "
            "october november december"
        ).split(),
        start=1,
    )
}
_CURRENT_ZIP_RE = re.compile(
    r'href="(?:download/)?releasepoints/us/pl/\d+/[^/"]+/xml_usc[0-9a-zA-Z]+@(?P<label>[^"/]+)\.zip"'
)
_CURRENT_HEADING_RE = re.compile(
    r'<h3 class="releasepointinformation">(?P<text>.*?)</h3>', re.DOTALL
)
_SECTION_START_RE = re.compile(r'<h3 class="releasepointinformation">')
_CHANGED_TITLE_RE = re.compile(
    r'<div class="usctitle(?:appendix)?changed" id="us/usc/t(?P<num>[0-9a-zA-Z]+)"'
)
_TITLES_RE = re.compile(r"affecting titles?\s+(?P<titles>[^.]+)", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")


class InventoryParseError(ValueError):
    """Raised when the release-points page yields nothing parseable — i.e. OLRC
    changed its markup and this module needs revisiting, rather than the site
    having genuinely zero release points."""


@dataclass(frozen=True, slots=True)
class ReleasePointEntry:
    """One release point as the inventory knows it."""

    label: str
    """`119-102not101` — unique, and the `@` suffix in every download URL."""

    currency_date: date
    titles_affected: tuple[str, ...]
    """Title numbers in OLRC's file-naming form: `('05', '16')`, appendices `18a`."""

    url: str
    """The RP's own page on uscode.house.gov."""

    description: str
    """The link text verbatim, kept so a surprising parse can be audited."""

    seq: int = -1
    """Global ordering, oldest = 0. Assigned by `parse_inventory` from page order."""

    def zip_url(self, title_num: str) -> str:
        """Download URL for one title's XML zip at this release point."""
        return title_zip_url(self.label, title_num)

    def as_json(self) -> dict[str, object]:
        """The `uscreleasepoints.json` record shape (loadusc-xcitedb's keys)."""
        return {
            "name": self.label,
            "date": self.currency_date.isoformat(),
            "titlesAffected": list(self.titles_affected),
            "url": self.url,
            "seq": self.seq,
            "description": self.description,
        }

    @classmethod
    def from_json(cls, record: dict[str, object]) -> "ReleasePointEntry":
        return cls(
            label=str(record["name"]),
            currency_date=date.fromisoformat(str(record["date"])),
            titles_affected=tuple(str(t) for t in record.get("titlesAffected", [])),  # type: ignore[union-attr]
            url=str(record.get("url", "")),
            description=str(record.get("description", "")),
            seq=int(record.get("seq", -1)),  # type: ignore[arg-type]
        )


@dataclass
class _Draft:
    """Mutable accumulator so duplicate `<li>` entries can merge before freezing."""

    label: str
    currency_date: date
    url: str
    description: str
    titles: list[str] = field(default_factory=list)


def title_zip_url(release_label: str, title_num: str) -> str:
    """`https://…/releasepoints/us/pl/119/99/xml_usc16@119-99.zip`.

    The path segment is the label's `{congress}/{law_num}[not…][u…]` form, which is
    the label with its `-` replaced by `/` — not a re-derivation, so `u1` and
    compound `not` labels come out right without special cases.
    """
    congress, remainder = release_label.split("-", 1)
    return (
        f"{DOWNLOAD_BASE_URL}releasepoints/us/pl/{congress}/{remainder}/"
        f"xml_usc{normalize_title_num(title_num)}@{release_label}.zip"
    )


def normalize_title_num(title_num: str) -> str:
    """`'16'` → `'16'`, `'5'` → `'05'`, `'18A'` → `'18a'` — OLRC's file-naming form."""
    cleaned = title_num.strip().lower()
    match = re.match(r"^(\d+)(a?)$", cleaned)
    if not match:
        raise ValueError(f"not a title number: {title_num!r}")
    return f"{int(match.group(1)):02d}{match.group(2)}"


def fetch_inventory_html(url: str = PRIOR_RELEASE_POINTS_URL, *, timeout: int = 60) -> str:
    """GET the release-points page. One request, descriptive UA (CLAUDE.md etiquette)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https host
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset)
    except urllib.error.HTTPError as error:
        raise_if_maintenance_response(error, url)
        raise


def detect_format(page: str, html: str, url: str) -> SourceFormat:
    """The registered format `html` is served in (`ingest.source_formats`).

    A page in no known format is checked for the maintenance notice first, which
    matches no format, and is otherwise an `InventoryParseError` naming the formats
    tried.
    """
    try:
        return source_formats.detect(page, html, url=url)
    except UnrecognisedSourceFormat as exc:
        raise_if_maintenance(html, url)
        raise InventoryParseError(str(exc)) from exc


def parse_inventory(html: str) -> list[ReleasePointEntry]:
    """Parse the prior-release-points page into entries, oldest first, `seq` assigned.

    Returned oldest-first because that is the order `seq` counts in and the order a
    backfill should ingest in; the page itself is newest-first. The page's format
    is detected first and decides the parser (`_PRIOR_PARSERS`).
    """
    source_format = detect_format(
        source_formats.PRIOR_RELEASE_POINTS, html, PRIOR_RELEASE_POINTS_URL
    )
    return _PRIOR_PARSERS[source_format.id](html)


def _parse_li_usc_rp(html: str) -> list[ReleasePointEntry]:
    """`prior-release-points/li-usc-rp-htm`: the label from
    `releasepoints/us/pl/119/99/usc-rp@119-99.htm`."""
    return _parse_li_entries(html, _HREF_RE, DOWNLOAD_BASE_URL)


def _parse_li_label_html(html: str) -> list[ReleasePointEntry]:
    """`prior-release-points/li-label-html`: the label from `download/119-121.html`."""
    return _parse_li_entries(html, _LABEL_HTML_HREF_RE, SITE_BASE_URL)


def _parse_li_entries(
    html: str, href_re: re.Pattern[str], url_base: str
) -> list[ReleasePointEntry]:
    """One `<li class="releasepoint">` per release point, newest first; the label
    from the href, the date and the changed titles from the link text."""
    body = _COMMENT_RE.sub("", html)
    drafts: dict[str, _Draft] = {}
    order: list[str] = []

    for href, raw_text in _ENTRY_RE.findall(body):
        href_match = href_re.search(href)
        if href_match is None:
            continue
        label = href_match.group("label")
        parse_label(label)  # reject anything that isn't a release-point label
        text = _clean_text(raw_text)
        entry_date = _parse_date(text)
        if entry_date is None:
            # Dropping a release point silently would leave a hole nothing later
            # notices — the ingest would just never be asked for that RP.
            warnings.warn(
                f"release point {label} has no parseable date, skipping: {text!r}",
                stacklevel=2,
            )
            continue
        titles = _parse_titles(text)

        draft = drafts.get(label)
        if draft is None:
            drafts[label] = _Draft(
                label=label,
                currency_date=entry_date,
                url=url_base + href,
                description=text,
                titles=list(titles),
            )
            order.append(label)
        else:
            # Same RP listed twice: union the titles (113-165's two entries carry
            # different ones), keep the first date and description.
            for title in titles:
                if title not in draft.titles:
                    draft.titles.append(title)

    if not drafts:
        raise InventoryParseError(
            f"no release points found — the markup at {PRIOR_RELEASE_POINTS_URL} "
            "has probably changed"
        )

    oldest_first = [drafts[label] for label in reversed(order)]
    return [
        ReleasePointEntry(
            label=draft.label,
            currency_date=draft.currency_date,
            titles_affected=tuple(draft.titles),
            url=draft.url,
            description=draft.description,
            seq=seq,
        )
        for seq, draft in enumerate(oldest_first)
    ]


def parse_current_release_point(html: str) -> ReleasePointEntry:
    """The current release point, from `download.html`. `seq` is left unset.

    The label comes from the per-title XML zip links (`xml_usc26@119-108.zip`),
    which must all name one label; the affected titles from the rows OLRC marks
    changed (`usctitlechanged`, `usctitleappendixchanged`), which it renders in
    bold. The date is in the heading or, since 2026-10-23, only in the
    description; the page's format is detected first and decides which.
    """
    source_format = detect_format(
        source_formats.CURRENT_RELEASE_POINT, html, CURRENT_RELEASE_POINT_URL
    )
    if source_format.id == "current-release-point/undated-heading":
        return _parse_undated_section(html, CURRENT_RELEASE_POINT_URL)
    return _parse_section(html, CURRENT_RELEASE_POINT_URL)


def parse_release_point_sections(html: str) -> list[ReleasePointEntry]:
    """`prior-release-points/rp-sections`, the prior page of 2026-10-12 (ADR-0091):
    its release points, oldest first, `seq` assigned from page order.

    One section per release point, each opened by its
    `<h3 class="releasepointinformation">` heading and laid out like the current
    release point's page. The prior page marks no changed titles, so an entry from
    it carries none; `merge_inventory` decides what that means. An empty list when
    the page has no such heading.
    """
    starts = [match.start() for match in _SECTION_START_RE.finditer(html)]
    entries: list[ReleasePointEntry] = []
    seen: set[str] = set()
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(html)
        entry = _parse_section(html[start:end], PRIOR_RELEASE_POINTS_URL)
        if entry.label not in seen:
            seen.add(entry.label)
            entries.append(entry)
    oldest_first = list(reversed(entries))
    for later, earlier in zip(oldest_first[1:], oldest_first):
        if later.currency_date < earlier.currency_date:
            raise InventoryParseError(
                f"{PRIOR_RELEASE_POINTS_URL} lists {later.label} ({later.currency_date}) "
                f"above {earlier.label} ({earlier.currency_date})"
            )
    return [replace(entry, seq=seq) for seq, entry in enumerate(oldest_first)]


def _parse_rp_sections(html: str) -> list[ReleasePointEntry]:
    entries = parse_release_point_sections(html)
    if not entries:
        raise InventoryParseError(f"no release point sections at {PRIOR_RELEASE_POINTS_URL}")
    return entries


_PRIOR_PARSERS: dict[str, Callable[[str], list[ReleasePointEntry]]] = {
    "prior-release-points/li-usc-rp-htm": _parse_li_usc_rp,
    "prior-release-points/rp-sections": _parse_rp_sections,
    "prior-release-points/li-label-html": _parse_li_label_html,
}
"""One parser per registered format of the prior page; `tests/test_source_formats.py`
holds the two key sets equal."""


def _section_label(html: str, url: str) -> str:
    """The one label every per-title XML zip link in `html` names."""
    labels = set(_CURRENT_ZIP_RE.findall(html))
    if len(labels) != 1:
        if not labels:
            raise_if_maintenance(html, url)
        raise InventoryParseError(
            f"expected one release point in the XML links at {url}, "
            f"found {sorted(labels) or 'none'}"
        )
    (label,) = labels
    parse_label(label)
    return label


def _rp_page_url(label: str) -> str:
    congress, remainder = label.split("-", 1)
    return f"{DOWNLOAD_BASE_URL}releasepoints/us/pl/{congress}/{remainder}/usc-rp@{label}.htm"


def _parse_section(html: str, url: str) -> ReleasePointEntry:
    """One release point's heading and download rows, as `download.html` lays
    them out and as each section of the relaunched prior page does: the date in
    the heading, a changed row's title in its `id`."""
    label = _section_label(html, url)

    heading = _CURRENT_HEADING_RE.search(html)
    heading_text = _clean_text(heading.group("text")) if heading else ""
    currency_date = _parse_date(heading_text)
    if currency_date is None:
        raise InventoryParseError(
            f"no currency date in the heading at {url}: {heading_text!r}"
        )

    titles: list[str] = []
    for num in _CHANGED_TITLE_RE.findall(html):
        normalized = normalize_title_num(num)
        if normalized not in titles:
            titles.append(normalized)

    return ReleasePointEntry(
        label=label,
        currency_date=currency_date,
        titles_affected=tuple(titles),
        url=_rp_page_url(label),
        description=f"{heading_text}{_affecting(tuple(titles))}.",
    )


def _parse_undated_section(html: str, url: str) -> ReleasePointEntry:
    """`current-release-point/undated-heading`: the heading names the law alone, the
    date is in "current through Public Law 119-124 (October 15, 2026)", and a
    changed row carries its title only in its own zip links."""
    label = _section_label(html, url)

    heading = _CURRENT_HEADING_RE.search(html)
    heading_text = _clean_text(heading.group("text")) if heading else ""
    parsed = parse_label(label)
    through = re.search(
        _CURRENT_THROUGH_RE.format(
            label=re.escape(label), law=re.escape(f"{parsed.congress}-{parsed.law_num}")
        ),
        _clean_text(html),
        re.IGNORECASE,
    )
    currency_date = _parse_date(through.group("date")) if through else None
    if currency_date is None:
        raise InventoryParseError(
            f"no currency date for {label} in the description at {url}"
        )

    titles: list[str] = []
    starts = [match.start() for match in _ITEM_START_RE.finditer(html)]
    for index, start in enumerate(starts):
        item = html[start : starts[index + 1] if index + 1 < len(starts) else len(html)]
        if not _CHANGED_ROW_RE.search(item):
            continue
        zip_match = _ITEM_ZIP_RE.search(item)
        if zip_match is None:
            raise InventoryParseError(
                f"a row marked changed at {url} links no XML zip: {_clean_text(item)[:80]!r}"
            )
        normalized = normalize_title_num(zip_match.group("num"))
        if normalized not in titles:
            titles.append(normalized)

    return ReleasePointEntry(
        label=label,
        currency_date=currency_date,
        titles_affected=tuple(titles),
        url=f"{SITE_BASE_URL}download/{label}.html",
        description=f"{heading_text} ({currency_date:%m/%d/%Y}){_affecting(tuple(titles))}.",
    )


def _affecting(titles: tuple[str, ...]) -> str:
    """`, affecting titles 26, 31` — the old prior page's own phrasing."""
    if not titles:
        return ""
    listed = ", ".join(t.lstrip("0").upper() for t in titles)
    return f", affecting title{'s' if len(titles) != 1 else ''} {listed}"


def with_current_release_point(
    entries: list[ReleasePointEntry], current: ReleasePointEntry
) -> list[ReleasePointEntry]:
    """`entries` (oldest first) with the current release point appended as the
    newest, unless the prior-release-points page already lists it."""
    if any(entry.label == current.label for entry in entries):
        return entries
    if entries and current.currency_date < entries[-1].currency_date:
        raise InventoryParseError(
            f"the current release point {current.label} ({current.currency_date}) is "
            f"older than the newest prior one, {entries[-1].label} "
            f"({entries[-1].currency_date})"
        )
    return [*entries, replace(current, seq=len(entries))]


def merge_inventory(
    known: list[ReleasePointEntry], published: list[ReleasePointEntry]
) -> list[ReleasePointEntry]:
    """The inventory this site holds, oldest first, with what the source now
    publishes added to it (ADR-0091, ADR-0094).

    `known` keeps its relative order and dates. A held release point takes the
    changed titles the source now lists for it (`correct_changed_titles`); one the
    source lists with no changed titles keeps what this site recorded. `published` may hold
    the whole history (the pre-2026-10-12 page) or only a window of it.

    A release point this site does not hold goes where the source lists it:
    immediately before the next release point on the source that this site does
    hold, or at the end. It may therefore land between two held release points —
    119-117, which the source stopped listing between 119-111 and 119-118 and
    listed again on 2026-10-23 — and every `seq` after it moves up by one.
    `seed_release_points` renumbers the whole table, so that is a renumbering and
    not a reordering.

    A new release point is fetched in full — every title the inventory has ever
    seen marked as changed — when the source does not say which titles changed,
    or when the release point before it on the source is not the one before it
    here: its changed titles are a delta from text this site does not hold.

    Raises `InventoryParseError` when the source orders release points this site
    holds differently, or places a new one before an earlier-dated or after a
    later-dated neighbour.
    """
    ordered = sorted(published, key=lambda entry: entry.seq)
    if not known:
        return [replace(entry, seq=seq) for seq, entry in enumerate(ordered)]

    known = correct_changed_titles(sorted(known, key=lambda entry: entry.seq), ordered)
    position = {entry.label: index for index, entry in enumerate(known)}

    previous = -1
    for entry in ordered:
        if entry.label not in position:
            continue
        if position[entry.label] < previous:
            raise InventoryParseError(
                f"the source orders {entry.label} differently from this site's inventory"
            )
        previous = position[entry.label]

    if all(entry.label in position for entry in ordered):
        return list(known)

    all_titles = tuple(
        sorted({normalize_title_num(t) for entry in known for t in entry.titles_affected})
    )
    merged = list(known)
    for index, entry in enumerate(ordered):
        if entry.label in position:
            continue
        successor = next(
            (later.label for later in ordered[index + 1 :] if later.label in position), None
        )
        at = next(i for i, held in enumerate(merged) if held.label == successor) if successor else len(merged)
        before = merged[at - 1] if at > 0 else None
        after = merged[at] if at < len(merged) else None
        if before is not None and entry.currency_date < before.currency_date:
            raise InventoryParseError(
                f"the source's new release point {entry.label} ({entry.currency_date}) is "
                f"older than {before.label} ({before.currency_date}), which precedes it"
            )
        if after is not None and entry.currency_date > after.currency_date:
            raise InventoryParseError(
                f"the source's new release point {entry.label} ({entry.currency_date}) is "
                f"newer than {after.label} ({after.currency_date}), which follows it"
            )
        listed_before = ordered[index - 1].label if index > 0 else None
        note = None
        if before is not None and listed_before != before.label:
            note = (
                f"The source lists no release point between {before.label} and this one, "
                "so every title is treated as changed."
            )
        elif before is not None and not entry.titles_affected:
            note = "The source does not mark the titles changed, so every title is treated as changed."
        if note is not None:
            entry = replace(
                entry, titles_affected=all_titles, description=f"{entry.description} {note}"
            )
        merged.insert(at, entry)
    return [replace(entry, seq=seq) for seq, entry in enumerate(merged)]


def correct_changed_titles(
    known: list[ReleasePointEntry], published: list[ReleasePointEntry]
) -> list[ReleasePointEntry]:
    """`known`, with each release point's changed titles replaced by the ones the
    source lists for it when the source lists any and they differ.

    119-118 and 119-121 were added while the source did not mark their changed
    titles, so they were recorded as changing every title (ADR-0091, ADR-0094);
    the source later marked 42 and 15. 119-134 was recorded from `download.html`
    on 2026-10-27 with Title 54 marked; its own page and the prior page no longer
    mark it. Only `titles_affected` and the description change: the order, date
    and `seq` stay this site's."""
    listed = {entry.label: entry for entry in published if entry.titles_affected}
    corrected: list[ReleasePointEntry] = []
    for entry in known:
        source = listed.get(entry.label)
        if source is not None and _title_set(source.titles_affected) != _title_set(
            entry.titles_affected
        ):
            entry = replace(
                entry,
                titles_affected=source.titles_affected,
                description=source.description or entry.description,
            )
        corrected.append(entry)
    return corrected


def corrected_labels(
    before: list[ReleasePointEntry], after: list[ReleasePointEntry]
) -> tuple[str, ...]:
    """The labels whose changed titles differ between two inventories."""
    old = {entry.label: _title_set(entry.titles_affected) for entry in before}
    return tuple(
        entry.label
        for entry in after
        if entry.label in old and old[entry.label] != _title_set(entry.titles_affected)
    )


def _title_set(titles: tuple[str, ...]) -> frozenset[str]:
    return frozenset(normalize_title_num(t) for t in titles)


@dataclass(frozen=True, slots=True)
class InventoryFetch:
    """What one read of the source's release-point pages found."""

    entries: list[ReleasePointEntry]
    formats: tuple[str, ...]
    """The `ingest.source_formats` id of each page read, in the order read."""
    current_through: CurrentThrough | None = None
    """The public law the source's banner says the Code is current through."""


@dataclass(frozen=True, slots=True)
class CurrentThrough:
    """"The United States Code Online is current through Public Law 119-136
    (October 22, 2026)." The law can be later than the newest release point: a law
    that changes no title gets no release point."""

    law: str
    date: date | None


def parse_current_through(html: str) -> CurrentThrough | None:
    """The banner sentence on the source's pages, or None when a page lacks it."""
    match = _CODE_CURRENT_THROUGH_RE.search(_clean_text(html))
    if match is None:
        return None
    return CurrentThrough(law=match.group("law"), date=_parse_date(match.group("date")))


def fetch_inventory(
    url: str = PRIOR_RELEASE_POINTS_URL,
    current_url: str | None = CURRENT_RELEASE_POINT_URL,
    known: list[ReleasePointEntry] | None = None,
) -> InventoryFetch:
    """Every release point, oldest first: the prior-release-points page plus the
    current release point, merged into `known` when it is given, and the format
    each page was served in. Two requests; `current_url=None` skips the second."""
    prior_html = fetch_inventory_html(url)
    formats = [detect_format(source_formats.PRIOR_RELEASE_POINTS, prior_html, url).id]
    entries = parse_inventory(prior_html)
    through = parse_current_through(prior_html)
    if current_url is not None:
        current_html = fetch_inventory_html(current_url)
        through = through or parse_current_through(current_html)
        formats.append(
            detect_format(source_formats.CURRENT_RELEASE_POINT, current_html, current_url).id
        )
        entries = with_current_release_point(entries, parse_current_release_point(current_html))
    if known:
        entries = merge_inventory(known, entries)
    return InventoryFetch(entries=entries, formats=tuple(formats), current_through=through)


def fetch_entries(
    url: str = PRIOR_RELEASE_POINTS_URL,
    current_url: str | None = CURRENT_RELEASE_POINT_URL,
    known: list[ReleasePointEntry] | None = None,
) -> list[ReleasePointEntry]:
    """`fetch_inventory`'s entries alone."""
    return fetch_inventory(url, current_url, known).entries


def write_inventory(
    entries: list[ReleasePointEntry],
    path: Path = INVENTORY_PATH,
    *,
    source_url: str = PRIOR_RELEASE_POINTS_URL,
) -> Path:
    """Write `uscreleasepoints.json` (newest first, as loadusc-xcitedb wrote it)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "source_url": source_url,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "count": len(entries),
        "releasePoints": [entry.as_json() for entry in reversed(entries)],
    }
    path.write_text(json.dumps(document, indent=2) + "\n")
    return path


def read_inventory(path: Path = INVENTORY_PATH) -> list[ReleasePointEntry]:
    """Read back `uscreleasepoints.json`, oldest first."""
    document = json.loads(path.read_text())
    entries = [ReleasePointEntry.from_json(r) for r in document["releasePoints"]]
    return sorted(entries, key=lambda e: e.seq)


def latest_release_affecting(
    entries: list[ReleasePointEntry], title_num: str, *, before_seq: int
) -> ReleasePointEntry | None:
    """The newest RP before `before_seq` whose `titlesAffected` includes `title_num`.

    This is how a *meaningfully different* prior release point is chosen (PLAN Day 1
    item 3): most release points leave most titles byte-identical, so an arbitrary
    neighbour would dedupe down to the same `section_versions` rows and demonstrate
    nothing.
    """
    wanted = normalize_title_num(title_num)
    candidates = [
        entry
        for entry in entries
        if entry.seq < before_seq
        and any(normalize_title_num(t) == wanted for t in entry.titles_affected)
    ]
    return max(candidates, key=lambda e: e.seq) if candidates else None


def seed_release_points(session: Session, entries: list[ReleasePointEntry]) -> tuple[int, int]:
    """Upsert `release_points` from the inventory. Returns `(inserted, updated)`.

    Existing rows are updated in place rather than replaced: `119-102not101` was
    ingested before the inventory existed and carries foreign keys from
    `section_versions`, `section_release_map` and `guid_map`. What it gets here is
    its *real* `currency_date` and its true global `seq`, replacing BUILDLOG 005's
    per-ingest stopgap.
    """
    existing = {rp.label: rp for rp in session.scalars(select(ReleasePoint))}
    inserted = updated = 0

    # Two passes over a unique column: clear `seq` on every existing row first, so
    # renumbering can't collide with a value another row still holds.
    offset = max((rp.seq for rp in existing.values()), default=0) + len(entries) + 1
    for row in existing.values():
        row.seq += offset
    session.flush()

    for entry in entries:
        parsed = parse_label(entry.label)
        row = existing.get(entry.label)
        if row is None:
            session.add(
                ReleasePoint(
                    congress=parsed.congress,
                    law_num=parsed.law_num,
                    excluded_laws=list(parsed.excluded_laws),
                    update_num=parsed.update_num,
                    label=entry.label,
                    currency_date=entry.currency_date,
                    seq=entry.seq,
                    titles_affected=list(entry.titles_affected),
                )
            )
            inserted += 1
        else:
            row.congress = parsed.congress
            row.law_num = parsed.law_num
            row.excluded_laws = list(parsed.excluded_laws)
            row.update_num = parsed.update_num
            row.currency_date = entry.currency_date
            row.seq = entry.seq
            row.titles_affected = list(entry.titles_affected)
            updated += 1
    session.flush()
    return inserted, updated


@dataclass(frozen=True, slots=True)
class CheckResult:
    """What one poll of uscode.house.gov found. Mirrors the `source_checks` row."""

    ok: bool
    entries: list[ReleasePointEntry]
    new_labels: tuple[str, ...]
    """Labels on the page that `release_points` did not already hold."""
    inserted: int = 0
    updated: int = 0
    error: str | None = None
    formats: tuple[str, ...] = ()
    """The format each page was served in (`ingest.source_formats`)."""
    corrected: tuple[str, ...] = ()
    """Held release points whose changed titles this check replaced with the
    source's (`correct_changed_titles`)."""

    @property
    def has_new_release_points(self) -> bool:
        return bool(self.new_labels)


def record_source_check(
    session: Session,
    *,
    source_url: str,
    ok: bool,
    entries: list[ReleasePointEntry] | None = None,
    new_labels: tuple[str, ...] = (),
    error: str | None = None,
    formats: tuple[str, ...] = (),
    current_through: CurrentThrough | None = None,
) -> SourceCheck:
    """Write one `source_checks` row. Called on success *and* on failure.

    The failure case is the one that matters: a check that could not reach the
    page still proves the checker itself is alive, and distinguishes "OLRC has
    published nothing new" from "we stopped asking three weeks ago". Nothing
    else in the system can tell those apart.
    """
    newest = entries[-1] if entries else None
    row = SourceCheck(
        source_url=source_url,
        ok=ok,
        release_points_seen=len(entries) if entries is not None else None,
        new_labels=list(new_labels),
        latest_label=newest.label if newest else None,
        latest_currency_date=newest.currency_date if newest else None,
        current_through_law=current_through.law if current_through else None,
        current_through_date=current_through.date if current_through else None,
        # Truncated: an error here is a one-line diagnosis, and a stack trace or
        # an HTML error page would push a status response into the kilobytes.
        error=(error[:500] if error else None),
        source_formats=list(formats),
    )
    session.add(row)
    return row


def known_entries(
    session: Session, base_path: Path | None = INVENTORY_PATH
) -> list[ReleasePointEntry]:
    """The release points `release_points` holds, oldest first, as inventory
    entries. The table has no URL or description, so those come from the
    inventory file at `base_path` when it names the label, and are rebuilt from
    the label and date when it does not."""
    base: dict[str, ReleasePointEntry] = {}
    if base_path is not None and base_path.exists():
        try:
            base = {entry.label: entry for entry in read_inventory(base_path)}
        except (OSError, ValueError, KeyError) as exc:
            warnings.warn(f"could not read {base_path}: {exc}", stacklevel=2)
    entries: list[ReleasePointEntry] = []
    for row in session.scalars(select(ReleasePoint).order_by(ReleasePoint.seq)):
        congress, remainder = row.label.split("-", 1)
        prior = base.get(row.label)
        entries.append(
            ReleasePointEntry(
                label=row.label,
                currency_date=row.currency_date,
                titles_affected=tuple(row.titles_affected or ()),
                url=prior.url
                if prior
                else f"{DOWNLOAD_BASE_URL}releasepoints/us/pl/{congress}/{remainder}/"
                f"usc-rp@{row.label}.htm",
                description=prior.description
                if prior
                else f"Public Law {row.label} ({row.currency_date:%m/%d/%Y})"
                f"{_affecting(tuple(row.titles_affected or ()))}.",
                seq=row.seq,
            )
        )
    if not entries:
        return sorted(base.values(), key=lambda entry: entry.seq)
    return entries


def poll_source(
    session: Session,
    *,
    url: str = PRIOR_RELEASE_POINTS_URL,
    current_url: str | None = CURRENT_RELEASE_POINT_URL,
    out_path: Path | None = INVENTORY_PATH,
    seed: bool = True,
    base_path: Path | None = INVENTORY_PATH,
) -> CheckResult:
    """Fetch the release-point pages, seed what is new, and record the check.

    Two network requests (the prior-release-points page and the current release
    point's page, each matched against `ingest.source_formats` before it is parsed,
    and the matched formats recorded) and one `source_checks` row per call, whatever happens. Commits nothing — the caller owns the
    transaction, because on the success path the check row and the release
    points it describes should land together or not at all.

    What the pages list is merged into the release points `release_points`
    already holds (`merge_inventory`), with the descriptions and URLs of the
    inventory file at `base_path` where it has them, because the relaunched
    prior page lists only a window of recent release points (ADR-0091).
    """
    try:
        held = known_entries(session, base_path)
        fetched = fetch_inventory(url, current_url, known=held)
    except Exception as exc:  # network, HTTP, InventoryParseError, or SourceUnderMaintenance
        record_source_check(session, source_url=url, ok=False, error=f"{type(exc).__name__}: {exc}")
        return CheckResult(ok=False, entries=[], new_labels=(), error=f"{type(exc).__name__}: {exc}")
    entries, formats = fetched.entries, fetched.formats

    # Computed BEFORE seeding, or seeding would make every label look known.
    known = {label for label in session.scalars(select(ReleasePoint.label))}

    # `merge_inventory` keeps every release point we already hold, so this holds
    # by construction; it stays as the backstop for a table that changed under
    # the poll. Acting on an inventory missing one we hold would be destructive
    # rather than merely wrong: `seed_release_points`
    # renumbers `seq` across the whole table, and a row absent from `entries`
    # keeps the large temporary offset it was given to avoid a unique-constraint
    # collision. That silently breaks the global ordering every release
    # comparison depends on (labels do not sort — gotcha 4). Refuse, and record
    # it as a failed check, because a page we will not act on is a page we did
    # not successfully read.
    seen = {entry.label for entry in entries}
    vanished = sorted(known - seen)
    if vanished:
        error = (
            f"{len(vanished)} release point(s) this database holds are missing from "
            f"the inventory ({', '.join(vanished[:5])}"
            f"{', …' if len(vanished) > 5 else ''}) — refusing to reseed from it"
        )
        record_source_check(session, source_url=url, ok=False, error=error, formats=formats)
        return CheckResult(ok=False, entries=[], new_labels=(), error=error, formats=formats)

    if out_path is not None:
        write_inventory(entries, out_path, source_url=url)

    new_labels = tuple(entry.label for entry in entries if entry.label not in known)
    corrected = corrected_labels(held, entries)

    inserted = updated = 0
    if seed:
        inserted, updated = seed_release_points(session, entries)

    record_source_check(
        session,
        source_url=url,
        ok=True,
        entries=entries,
        new_labels=new_labels,
        formats=formats,
        current_through=fetched.current_through,
    )
    return CheckResult(
        ok=True,
        entries=entries,
        new_labels=new_labels,
        inserted=inserted,
        updated=updated,
        formats=formats,
        corrected=corrected,
    )


def _clean_text(raw: str) -> str:
    return " ".join(_TAG_RE.sub("", raw).split())


def _parse_date(text: str) -> date | None:
    """The release point's currency date, out of prose.

    First `M/D/YYYY` wins: a later date in the same entry is a qualifier, as in
    118-250's "…and including Public Law 119-1 (January 29, 2025)". A spelled-out
    date is only used when there is no numeric one at all — true for exactly one
    entry, 115-40u1's "(effective July 1, 2017)", which would otherwise be dropped
    from the inventory in silence.
    """
    match = _DATE_RE.search(text)
    if match is not None:
        return date(
            int(match.group("year")), int(match.group("month")), int(match.group("day"))
        )
    long_match = _LONG_DATE_RE.search(text)
    if long_match is None:
        return None
    return date(
        int(long_match.group("year")),
        _MONTHS[long_match.group("month").lower()],
        int(long_match.group("day")),
    )


def _parse_titles(text: str) -> tuple[str, ...]:
    match = _TITLES_RE.search(text)
    if match is None:
        return ()
    titles: list[str] = []
    for token in re.split(r",|\band\b", match.group("titles")):
        token = token.strip()
        if not token:
            continue
        try:
            normalized = normalize_title_num(token)
        except ValueError:
            continue  # e.g. "all titles" prose — recorded in `description`
        if normalized not in titles:
            titles.append(normalized)
    return tuple(titles)
