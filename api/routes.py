"""The machine surface: PLAN §4's routes under `/api/v1`, and nothing else.

Two families, on purpose:

  * **`/api/v1/us/usc/…`** mirrors the USLM `@identifier` exactly, so a citation is
    a URL and a URL is a citation. One handler serves it, because the identifier
    decides what the thing *is* — `/us/usc/t16/ch1` is a TOC node,
    `/us/usc/t16/s45f/c/5` is a provision inside a section — and a caller shouldn't
    have to know which before asking.
  * **`/api/v1/{sections,releases,titles}/…`** for everything that is about a
    provision rather than being one: neighbours, version timeline, release points.

No SQL and no version-resolution logic lives here (CLAUDE.md architecture rule 1);
handlers resolve a release point, ask the `Repository`, and shape the answer.

Machine formats only (ADR-0010): JSON by default, verbatim USLM for `?format=xml`
or an XML `Accept:`. A browser's `Accept: text/html` gets JSON here rather than a
template — the surface that answers people is `/app`, and the bare citation URL
`/us/usc/…` is the redirector that sends each caller to the right one.
"""

from __future__ import annotations

import datetime
import hashlib
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import TypeAdapter

from api.cache import ResponseCacheDep
from api.diff import cached_diff_ops, diff_ops, strip_guids
from api.schemas import (
    CitationOut,
    CorpusStatusOut,
    DiffOpOut,
    DiffOut,
    DiffSectionOut,
    ErrorOut,
    FingerprintMatchOut,
    FingerprintOut,
    GuidOut,
    NeighborsOut,
    ReleaseOut,
    SectionOut,
    SourceCheckOut,
    StatusOut,
    TitleOut,
    TocEntryOut,
    TocOut,
    VersionAtDateOut,
    VersionOut,
    VersionWindowOut,
    VersionsOut,
)
from citeparse import ParsedCitation, parse_citation
from params import (
    IMMUTABLE,
    MACHINE_FORMATS,
    DateParam,
    FormatParam,
    LayersDep,
    ReleaseParam,
    RepositoryDep,
    cache_control,
    global_rate_limit,
    if_none_match,
    negotiated_format,
    normalize_identifier,
    not_found,
    parse_date_param,
    public_cache,
    rate_limit,
    resolve_release_or_404,
    served_note,
)
from storage import (
    SOURCE_URL,
    LayersRepository,
    Repository,
    ResolvedRelease,
    SectionResult,
    TocEntry,
    cache_key,
    get_cache,
    title_num_from_identifier,
    versions_in_window,
)

api = APIRouter(
    prefix="/api/v1",
    tags=["api"],
    # Every route on this surface is public and cacheable; the section handler
    # overrides this with `immutable` when the release point was pinned.
    dependencies=[Depends(public_cache)],
)

# Rate limits (ADR-0029). Sized by what a route costs and by who calls it — the
# reasoning is in `params.py`'s rate-limiting section, and the short version is
# that anything the reader's server-side render calls arrives from one address
# for the whole readership, so it is sized for a server.

_limit_citation = rate_limit("citation", capacity=120, per_second=10.0)
"""Called by `/app/goto` on the server, so it is a server's budget. The parse
itself is pure and cheap (`citeparse`); the `labels()` existence check behind it
is not free."""

_limit_labels = rate_limit("labels", capacity=300, per_second=30.0)
"""One call per section page rendered, server-side, for the whole readership —
so this is the most generous of the three. What it bounds is the fan-out: the
`identifier` list is now capped at 100, and this caps how often a caller may
send a full one."""

_limit_fingerprint = rate_limit("fingerprint", capacity=60, per_second=2.0)
"""One indexed lookup per call (ADR-0127). Called from a reader's browser on
`/app/verify`, so it is a person's budget."""

_limit_diff = rate_limit("diff", capacity=5, per_second=0.2)
"""The tight one, and the reason this work exists. `api/diff.py` sets
`Diff_Timeout = 0`, deliberately removing diff-match-patch's only runtime bound,
and `docs/verification/loadtest.json` measured ~0.45 rps failing entirely past
~10 concurrent. Nothing calls this server-side any more — ADR-0026 moved the
reader onto its own text redline — so this budget is a person's, and 12/minute
after a burst of 5 is more than a person reading redlines will ever want."""



_limit_axis = global_rate_limit("axis", capacity=120, per_second=6.0)
"""The permutation axis, budgeted for everyone outside the deployment at once
(ADR-0088).

A pinned request — `?release=`, `?date=` or `?id=` — is what a scrape of the
~25-million-page space behind this site is made of, and the scrape measured on
2026-09-19 spread itself over 11,835 addresses so that no per-caller budget
ever saw a second request. This one is not per caller: six a second, sustained,
for the whole outside world, above a burst of 120. The reader's own server-side
calls are exempt (`is_internal_caller`); its readers are bounded by the cookie
gate at the proxy and by `frontend/src/middleware.ts`.

Six a second is above anything this box can render and well above measured
human use; what it bounds is the case where the reader is being consumed by
something that is not reading it."""


def _limit_pinned(request: Request) -> None:
    """Apply the axis budget only to a request that pins a release point.

    An unpinned request is the current text of one section — the thing a person
    or a search engine asks for, and the thing the corpus cache answers from
    (ADR-0078). It is the pinned forms that multiply out into the permutation
    space, so they are what carries the budget."""
    params = request.query_params
    if params.get("release") or params.get("date") or params.get("id"):
        _limit_axis(request)


def _limit_versions_window(request: Request) -> None:
    """The diff's budget, applied to the versions route only when a date window
    is asked for (ADR-0084). A plain timeline is cached and cheap; a windowed
    one resolves two release points, reads two texts and computes a redline,
    which is what `_limit_diff` exists to bound."""
    if request.query_params.get("from") or request.query_params.get("to"):
        _limit_diff(request)


# What `ResponseCacheDep.through` stores for each cached route (ADR-0078): the
# route's own response type, dumped `by_alias` so the stored JSON is the wire
# JSON. One adapter per shape, module-level, because building one is not free.
_RELEASES_PAYLOAD = TypeAdapter(list[ReleaseOut])
_TITLES_PAYLOAD = TypeAdapter(list[TitleOut])
_VERSIONS_PAYLOAD = TypeAdapter(VersionsOut)
_TOC_PAYLOAD = TypeAdapter(TocOut)
_LABELS_PAYLOAD = TypeAdapter(dict[str, TocEntryOut])


@api.get("/releases", response_model=list[ReleaseOut], summary="All release points")
def list_releases(
    repository: RepositoryDep,
    cache: ResponseCacheDep,
    title: str | None = Query(
        default=None, description="Only release points that changed this title."
    ),
    ingested_title: str | None = Query(
        default=None,
        description="Only release points this database actually holds this title "
        "at — what a release picker can offer without offering empty answers.",
    ),
) -> list[ReleaseOut]:
    """Every known release point, newest first.

    `titles_affected` is what OLRC says the release point changed;
    `ingested_titles` is what this database actually holds for it. The two differ
    for as long as the backfill is incomplete, and conflating them would make an
    empty answer look like a missing law — which is why they are two parameters
    and not one.
    """

    def compute() -> list[ReleaseOut]:
        releases = repository.list_releases(title_num=title)
        if ingested_title is not None:
            releases = [r for r in releases if ingested_title in r.ingested_titles]
        return [ReleaseOut.of(r) for r in releases]

    # The slowest unlimited route on the deployed box (27 ms and 44 KB at the
    # container for `?ingested_title=16`), asked for by every section page.
    return cache.through(
        _RELEASES_PAYLOAD, "releases", (title or "", ingested_title or ""), compute
    )


@api.get(
    "/status",
    response_model=StatusOut,
    summary="How current this mirror is, and when it last checked",
)
def status(repository: RepositoryDep) -> StatusOut:
    """What this deployment holds, and when it last asked OLRC what exists.

    A versioned mirror of a living source has two ways of being wrong and only
    one of them is visible from the text: it can be missing a release point
    that was published last week, or it can have stopped asking altogether. The
    second is the dangerous one, because a corpus that has quietly stopped
    updating is indistinguishable from a corpus with nothing to update — every
    page still renders, every date still looks authoritative. So the answer
    here is two facts side by side: the newest release point loaded, and the
    timestamp of the last poll of uscode.house.gov.

    Polled daily; `stale` goes true after a week without a successful check
    (`storage.SOURCE_CHECK_STALE_AFTER`).

    A third way of being wrong is a load that started and did not finish
    (ADR-0082): the release point is known and the title is served from the
    one before it. `corpus.incomplete_loads` and `corpus.unloaded_titles` name
    those pairs, and `deploy/update-corpus.sh` publishes their count as a
    CloudWatch metric after every run.
    """
    check = repository.last_source_check()
    releases = repository.list_releases()
    health = repository.corpus_health()
    loaded = next((r for r in releases if r.ingested_titles), None)

    behind_by = None
    if check is not None and check.ok and check.latest_label is not None:
        # Count by `seq`, the inventory's own global ordering — release-point
        # labels do not sort (gotcha 4), and comparing dates would tie.
        by_label = {r.label: r for r in releases}
        published = by_label.get(check.latest_label)
        if published is not None and loaded is not None:
            behind_by = sum(
                1 for r in releases if loaded.seq < r.seq <= published.seq
            )

    return StatusOut(
        source=SourceCheckOut.of(check, url=SOURCE_URL),
        corpus=CorpusStatusOut(
            latest_release=loaded.label if loaded else None,
            latest_currency_date=loaded.currency_date if loaded else None,
            release_points_known=len(releases),
            behind_by=behind_by,
            incomplete_loads=list(health.incomplete_loads),
            unloaded_titles=list(health.unloaded_titles),
            newest_complete_release=health.newest_complete_label,
        ),
    )


@api.get("/titles", response_model=list[TitleOut], summary="Ingested titles")
def list_titles(repository: RepositoryDep, cache: ResponseCacheDep) -> list[TitleOut]:
    """Every ingested title, in the Code's own order — `1, 2, … 5, 5a, 6, … 11,
    11a, 12, …` (ADR-0025). The ordering is the Repository's contract, not this
    handler's, so the same list arrives sorted from any implementation."""
    return cache.through(
        _TITLES_PAYLOAD,
        "titles",
        (),
        lambda: [TitleOut.of(t) for t in repository.list_titles()],
    )


@api.get(
    "/citation",
    response_model=CitationOut,
    responses={422: {"model": ErrorOut}, 429: {"model": ErrorOut}},
    summary="A typed citation, resolved to an identifier",
    dependencies=[Depends(_limit_citation)],
)
def citation_lookup(
    repository: RepositoryDep,
    q: Annotated[
        str,
        Query(
            description="A citation in more or less any written form.",
            examples=["11 usc 523(a)(1)", "16 U.S.C. § 45f(c)(5)", "5 USC App. 3"],
        ),
    ],
    release: ReleaseParam = None,
    date: DateParam = None,
) -> CitationOut:
    """`11 usc 523(a)(1)` → `/us/usc/t11/s523/a/1`, and whether it is there.

    Parsing is `citeparse.parse_citation`, which is pure — it knows what string
    a citation names and nothing about what exists. Existence is answered here,
    with the batched `labels()` lookup already built for citation hover text, so
    this costs one query and needs no new `Repository` method (architecture
    rule 1).

    A string that cannot be parsed is a 422: the request was malformed. A string
    that parses but names nothing loaded is a **200 with `exists: false`** — it
    is a well-formed question with the answer "not here", and telling the reader
    which part was wrong beats an error page.
    """
    parsed = parse_citation(q)
    if parsed is None:
        raise HTTPException(
            status_code=422,
            detail=(
                f"{q!r} is not a citation this site can read. Try "
                "'11 usc 523', '11 U.S.C. § 523(a)(1)', 'section 523 of title 11', "
                "'11/523', or '/us/usc/t11/s523'."
            ),
        )

    resolved = resolve_release_or_404(
        repository,
        release=release,
        on_date=parse_date_param(date),
        title_num=parsed.title_num,
    )
    entry, actual = _locate(repository, parsed, resolved)
    return CitationOut.of(
        parsed,
        q,
        entry=entry,
        actual=actual,
        release=resolved.release,
        message=None if entry else _why_not(parsed),
    )


def _locate(
    repository: Repository, parsed: ParsedCitation, resolved: ResolvedRelease
) -> tuple[TocEntry | None, str | None]:
    """Find what the citation named, and under which spelling.

    Two wrinkles, both discovered by typing citations at it rather than by
    reading the schema:

    **Dashes.** OLRC writes section numbers with an EN DASH — `/us/usc/t16/s45a–1`
    — and 5,697 of 65,938 loaded sections contain one while *none* contains a
    plain hyphen. A reader typing `42 USC 2000e-2` on an ordinary keyboard would
    otherwise match nothing. `parsed.section_variants` supplies the spellings and
    they all go into the one batched `labels()` call, so trying three costs what
    trying one did.

    **Structure and titles are not sections.** `labels()` answers about sections,
    so `11 USC ch. 5` and `title 11` came back `exists: false` while sitting in
    the database. Those go to `get_toc`, which is what they are.
    """
    if parsed.kind == "section":
        found = repository.labels(list(parsed.section_variants), resolved)
        for candidate in parsed.section_variants:
            if candidate in found:
                return found[candidate], candidate
        return None, None

    for candidate in parsed.section_variants:
        toc = repository.get_toc(candidate, resolved)
        if toc is not None:
            return toc.node, candidate
    return None, None


#: `/us/usc/t5a/s3` — an appendix title followed straight by a flat section
#: number. OLRC publishes no such identifier: 0 of the corpus's 461 appendix
#: sections use this form (see `citeparse`'s class docstring). The real ones put
#: the enacting law or act between the two, which is why matching on `/s` here
#: cannot catch a reachable identifier.
_FLAT_APPENDIX = re.compile(r"^/us/usc/t(\d+)a/s")


def _appendix_hint(identifier: str) -> str | None:
    """Why a flat appendix section resolves to nothing, or None.

    Written against the identifier rather than against a `ParsedCitation`, so
    the citation endpoint and the identifier lookup give the same answer to the
    same question — a reader who types `5 USC App. 3` into the box and a reader
    who lands on `/us/usc/t5a/s3` have made one mistake, not two.
    """
    match = _FLAT_APPENDIX.match(identifier)
    if match is None:
        return None
    return (
        f"Title {match.group(1)} Appendix is published under the law that enacted "
        "each provision, not under a flat section number. Its identifiers look "
        "like /us/usc/t5a/pl/92/463/s1 (by public law) or "
        "/us/usc/t50a/act/1917-05-18/ch15/s212 (by act and date). This site "
        f"cannot yet translate {identifier} into one of those."
    )


def _why_not(parsed: ParsedCitation) -> str | None:
    """Something specific to say when a well-formed citation resolves to nothing.

    Only the case this site can actually diagnose. Everything else gets no
    message, because "not found" with a confident-sounding invented reason is
    worse than "not found".
    """
    if parsed.appendix and parsed.kind != "title":
        return _appendix_hint(parsed.identifier)
    return None


@api.get(
    "/sections/{identifier:path}/neighbors",
    response_model=NeighborsOut,
    summary="Previous and next section in reading order",
)
def neighbors(
    identifier: str,
    repository: RepositoryDep,
    release: ReleaseParam = None,
    date: DateParam = None,
) -> NeighborsOut:
    """Reading order at one release point, skipping nothing: repealed, omitted and
    transferred sections keep their place and arrive badged (gotcha 9)."""
    path = normalize_identifier(identifier)
    resolved = _resolve_for(repository, path, release, date)
    result = repository.neighbors(path, resolved)
    if result is None:
        raise HTTPException(status_code=404, detail=not_found(path, resolved))
    return NeighborsOut.of(result)


@api.get(
    "/labels",
    response_model=dict[str, TocEntryOut],
    responses={429: {"model": ErrorOut}},
    summary="Num and heading for many identifiers at once",
    dependencies=[Depends(_limit_labels)],
)
def labels(
    repository: RepositoryDep,
    cache: ResponseCacheDep,
    identifier: Annotated[
        list[str],
        Query(
            description="Repeat once per identifier, up to 100 per request; more "
            "than that is a 422. Unknown identifiers are absent from the answer "
            "rather than an error.",
            examples=[["/us/usc/t16/s45f", "/us/usc/t16/s1"]],
            # The list fans into one `IN (...)`, so an unbounded one is an
            # unbounded query (ADR-0029).
            #
            # "The densest section carries a few dozen cross references" is what
            # this comment used to say, and it was an estimate. Measured over
            # all 489,738 stored versions: the densest carries 1,011, and 4,221
            # of them carry more than 100. 3 U.S.C. § 301 has 242 distinct ones,
            # and every reader request for it was a 422 here and a 500 upstairs.
            #
            # The bound stays — it is the protection, and a caller that needs
            # more asks more than once (`LABELS_PER_REQUEST` in
            # `frontend/src/lib/api.ts`, which batches to exactly this size).
            max_length=100,
        ),
    ],
    release: ReleaseParam = None,
    date: DateParam = None,
) -> dict[str, TocEntryOut]:
    """What a list of citations *say*, in one request.

    A section's text can carry forty cross references, and a reader that labels
    them — hover text, so a citation is legible without following it — has to ask
    once, not forty times. **At most 100 identifiers per request**; a caller with
    more asks more than once.
    """
    paths = [normalize_identifier(one) for one in identifier]
    resolved = resolve_release_or_404(
        repository,
        release=release,
        on_date=parse_date_param(date),
        title_num=next(
            (
                num
                for num in map(title_num_from_identifier, paths)
                if num is not None
            ),
            None,
        ),
    )
    # Keyed on the *resolved* label plus a digest of the list — a hundred
    # identifiers verbatim is a kilobyte of key. Resolving before the
    # generation read is fine: the label lands in the key, so a stale
    # resolution names a stale key, never mislabels a fresh one.
    digest = hashlib.sha256("\n".join(paths).encode()).hexdigest()
    return cache.through(
        _LABELS_PAYLOAD,
        "labels",
        (resolved.release.label, digest),
        lambda: {
            found: TocEntryOut.of(entry)
            for found, entry in repository.labels(paths, resolved).items()
        },
    )


@api.get(
    "/sections/{identifier:path}/versions",
    response_model=VersionsOut,
    summary="Release points at which a section changed, or whether it changed between two dates",
    responses={404: {"model": ErrorOut}, 422: {"model": ErrorOut}, 429: {"model": ErrorOut}},
    dependencies=[Depends(_limit_versions_window)],
)
def versions(
    identifier: str,
    repository: RepositoryDep,
    cache: ResponseCacheDep,
    from_: str | None = Query(
        default=None,
        alias="from",
        description=(
            "Start of a date window, `YYYY-MM-DD` or `MM/DD/YYYY`. Resolves to "
            "the newest release point on or before it. With it, the response "
            "carries `window` and `versions` is cut down to the window."
        ),
        examples=["06/12/2026"],
    ),
    to: str | None = Query(
        default=None,
        description=(
            "End of the date window, same forms. Defaults to today — the newest "
            "release point — and needs `from`; a `to` alone is a 422, as is a "
            "`to` before its `from`."
        ),
        examples=["07/12/2026"],
    ),
) -> VersionsOut:
    """The section's change timeline — one entry per distinct text, not one per
    release point, since most release points leave most sections untouched.
    Each entry names the release point its text first appeared at and the
    newest one publishing it, with their currency dates.

    With `from` (and optionally `to`), the answer to whether the section
    changed between two dates (ADR-0084): each date resolves to the newest
    release point on or before it, the way `?date=` does everywhere else, and
    `window` reports the section at each end, `changed`, the kinds of change
    that arrived in between, and the guid-stripped diff. `versions` is then
    the entries in force at some release point in the window. A release point
    whose label excludes laws carries its `caveat` on the end it resolves
    to — the text there is not fully current through the date.

    The windowed form shares the diff route's rate limit."""
    path = normalize_identifier(identifier)
    from_date = parse_date_param(from_)
    to_date = parse_date_param(to)

    if from_date is None and to_date is None:

        def compute() -> VersionsOut:
            found = repository.versions(path)
            if not found:
                # Raised inside `compute`, so a 404 is never stored: an identifier
                # asked for before its section loads answers correctly right after.
                raise HTTPException(status_code=404, detail=f"no section at {path}")
            return VersionsOut(
                identifier=path, versions=[VersionOut.of(version) for version in found]
            )

        return cache.through(_VERSIONS_PAYLOAD, "versions", (path,), compute)

    if from_date is None:
        raise HTTPException(
            status_code=422,
            detail="`to` needs a `from`: the window runs from `from` to `to`, "
            "or to today when `to` is omitted",
        )
    if to_date is None:
        to_date = datetime.date.today()
    if from_date > to_date:
        raise HTTPException(
            status_code=422,
            detail=f"from {from_date.isoformat()} is after to {to_date.isoformat()}",
        )

    title_num = title_num_from_identifier(path)
    start = resolve_release_or_404(
        repository, release=None, on_date=from_date, title_num=title_num
    )
    end = resolve_release_or_404(
        repository, release=None, on_date=to_date, title_num=title_num
    )

    found = repository.versions(path)
    if not found:
        raise HTTPException(status_code=404, detail=f"no section at {path}")

    from_section = repository.get_section(path, start)
    to_section = repository.get_section(path, end)
    if from_section is None and to_section is None:
        first = found[0].first_release
        since = (
            f"; it is first published at {first.label} "
            f"({first.currency_date.isoformat()})"
            if first
            else ""
        )
        raise HTTPException(
            status_code=404,
            detail=f"{path} is not in the Code at {start.release.label} "
            f"({start.release.currency_date.isoformat()}) or at "
            f"{end.release.label} ({end.release.currency_date.isoformat()}){since}",
        )

    window = versions_in_window(found, start.release, end.release)
    ops = (
        _redline_ops(cache, path, from_section, to_section, strip=True)
        if from_section is not None and to_section is not None
        else None
    )
    changed = (
        from_section is None
        or to_section is None
        or from_section.content_hash != to_section.content_hash
    )
    return VersionsOut(
        identifier=path,
        versions=[VersionOut.of(version) for version in window.versions],
        window=VersionWindowOut(
            from_=VersionAtDateOut.of(
                from_date,
                start,
                from_section,
                served_note(from_section, start) if from_section else None,
            ),
            to=VersionAtDateOut.of(
                to_date,
                end,
                to_section,
                served_note(to_section, end) if to_section else None,
            ),
            changed=changed,
            change_kinds=list(window.change_kinds),
            diff=[DiffOpOut.of(op) for op in ops] if ops is not None else None,
        ),
    )


def _redline_ops(
    cache: ResponseCacheDep,
    path: str,
    from_section: SectionResult,
    to_section: SectionResult,
    *,
    strip: bool,
) -> list:
    """The diff between two texts of one section, memoised on the release
    points the texts were *served from* (ADR-0066, ADR-0078).

    `served_from` rather than the label asked for: the text is a function of
    the release point it was read at, so two requests that resolve to one
    served-from pair share one redline, and a pair that no request pinned —
    two dates — is as cacheable as a pinned one. The generation joins the key,
    so a re-load can never serve a stale redline; the same key addresses the
    Redis tier."""
    from_xml = strip_guids(from_section.xml) if strip else from_section.xml
    to_xml = strip_guids(to_section.xml) if strip else to_section.xml
    generation = cache.generation
    from_label = from_section.served_from.label
    to_label = to_section.served_from.label
    return cached_diff_ops(
        (generation, path, from_label, to_label, strip),
        from_xml,
        to_xml,
        remote=get_cache(),
        remote_key=cache_key(
            f"g{generation}",
            "diff",
            path,
            from_label,
            to_label,
            "strip" if strip else "keep",
        ),
    )


@api.get(
    "/sections/{identifier:path}/diff",
    response_model=DiffOut,
    summary="A redline between two release points of a section",
    responses={404: {"model": ErrorOut}, 429: {"model": ErrorOut}},
    dependencies=[Depends(_limit_diff)],
)
def diff(
    identifier: str,
    response: Response,
    repository: RepositoryDep,
    cache: ResponseCacheDep,
    from_: str = Query(
        alias="from", description="Release point label to diff from.", examples=["119-99"]
    ),
    to: str = Query(description="Release point label to diff to.", examples=["119-102not101"]),
    guids: Literal["strip", "keep"] = Query(
        default="strip",
        description=(
            "Whether `@id` guids take part in the diff. They regenerate at every "
            "release point by design (ADR-0003), so `strip` — the default — "
            "compares what the section says. `keep` diffs the bytes as stored."
        ),
    ),
) -> DiffOut:
    """Diffs the two release points' XML (docs/adr/0016): a generic text diff,
    computed here because it needs no USLM vocabulary at all — presentation
    (wrapping `ops` in `<ins>`/`<del>`) is `frontend/src/lib`'s job, same as the
    section renderer itself.

    `@id` guids are dropped before the comparison unless `guids=keep`. They are
    regenerated at every release point whether or not the law changed (gotcha
    1), so about half of what this endpoint used to report was identifier churn
    — 31 of § 45f's 51 ops — and computing it was about half the cost."""
    path = normalize_identifier(identifier)
    title_num = title_num_from_identifier(path)
    from_resolved = resolve_release_or_404(
        repository, release=from_, on_date=None, title_num=title_num
    )
    to_resolved = resolve_release_or_404(
        repository, release=to, on_date=None, title_num=title_num
    )

    from_section = repository.get_section(path, from_resolved)
    if from_section is None:
        raise HTTPException(status_code=404, detail=not_found(path, from_resolved))
    to_section = repository.get_section(path, to_resolved)
    if to_section is None:
        raise HTTPException(status_code=404, detail=not_found(path, to_resolved))

    pinned = from_resolved.is_exact and to_resolved.is_exact
    if pinned:
        # Both endpoints pinned: the redline between two published release points
        # is as fixed as the two texts it is drawn from.
        response.headers["Cache-Control"] = IMMUTABLE

    strip = guids == "strip"

    # Memoised on the release points the texts were served from, and only
    # when both labels were pinned: an unpinned label names a different
    # release point the moment a newer one is loaded, so caching under it
    # would serve a redline for a pair the URL no longer means. The key and
    # the Redis tier are `_redline_ops`'s (ADR-0078, ADR-0084).
    if pinned:
        ops = _redline_ops(cache, path, from_section, to_section, strip=strip)
    else:
        from_xml = strip_guids(from_section.xml) if strip else from_section.xml
        to_xml = strip_guids(to_section.xml) if strip else to_section.xml
        ops = diff_ops(from_xml, to_xml)

    return DiffOut(
        identifier=path,
        from_=DiffSectionOut.of(from_section),
        to=DiffSectionOut.of(to_section),
        guids=guids,
        ops=[DiffOpOut.of(op) for op in ops],
    )


@api.get(
    "/us/usc/",
    response_model=GuidOut,
    dependencies=[Depends(_limit_pinned)],
    tags=["us code"],
    summary="Look a provision up by its XML @id",
    responses={404: {"model": ErrorOut}},
)
def lookup_by_guid(
    repository: RepositoryDep,
    id: str = Query(
        description="An `@id` guid from the USLM, e.g. "
        "`id0b32dff7-810c-11f1-b7ce-bdea3d14cbdd`.",
        examples=["id0b32dff7-810c-11f1-b7ce-bdea3d14cbdd"],
    ),
) -> GuidOut:
    """No release parameter, by design: a guid identifies (provision, release point)
    on its own, which makes it the stable citation for *this exact text at this
    exact moment* (ADR-0003)."""
    resolution = repository.resolve_id(id)
    if resolution is None:
        raise HTTPException(status_code=404, detail=f"no provision with @id {id!r}")
    return GuidOut.of(resolution)


_FINGERPRINT = re.compile(r"^(?:sha256:)?(?P<hex>[0-9a-fA-F]{64})$")
_FINGERPRINT_LIMIT = 100


@api.get(
    "/fingerprints/{fingerprint}",
    response_model=FingerprintOut,
    dependencies=[Depends(_limit_fingerprint)],
    summary="The sections whose text has a fingerprint",
    responses={422: {"model": ErrorOut}, 429: {"model": ErrorOut}},
)
def fingerprint_lookup(
    fingerprint: str,
    repository: RepositoryDep,
) -> FingerprintOut:
    """Which sections, at which release points, have the canonical text whose
    `usc-text-v1` fingerprint is `fingerprint` (ADR-0127).

    `fingerprint` is `sha256:` and 64 hex digits, as a section answer's
    `text_fingerprint` gives it, or the 64 digits alone. Compute one for a copy
    of a section's text with `verify-law-doc`:
    `python -m verify_law_doc fingerprint --xml section.xml`, or the same
    command without `--xml` for plain text.
    """
    match = _FINGERPRINT.match(fingerprint.strip())
    if match is None:
        raise HTTPException(
            status_code=422,
            detail="a fingerprint is sha256: followed by 64 hex digits",
        )
    hex_digits = match.group("hex").lower()
    found = repository.fingerprint_matches(
        bytes.fromhex(hex_digits), limit=_FINGERPRINT_LIMIT + 1
    )
    return FingerprintOut(
        fingerprint="sha256:" + hex_digits,
        matches=[FingerprintMatchOut.of(one) for one in found[:_FINGERPRINT_LIMIT]],
        truncated=len(found) > _FINGERPRINT_LIMIT,
    )


@api.get(
    "/us/usc/{identifier:path}",
    dependencies=[Depends(_limit_pinned)],
    tags=["us code"],
    summary="A provision, section, or table-of-contents node by identifier",
    response_model=None,
    responses={
        200: {
            "content": {
                "application/json": {},
                "application/xml": {},
            }
        },
        404: {"model": ErrorOut},
        409: {"model": ErrorOut},
    },
)
def get_by_identifier(
    identifier: str,
    request: Request,
    repository: RepositoryDep,
    cache: ResponseCacheDep,
    layers: LayersDep,
    release: ReleaseParam = None,
    date: DateParam = None,
    format: FormatParam = None,
) -> Response | SectionOut | TocOut:
    """Resolve a US Code identifier at a release point.

    Longest-prefix match means `/us/usc/t16/s45f/c/5` returns section 45f *with*
    paragraph (c)(5) extracted and anchored, rather than the paragraph alone —
    sub-section provisions are cut from the section at request time (ADR-0001), so
    the reader never loses context.

    If the identifier names no section, it is tried as a structural node, and a
    table of contents comes back instead.
    """
    path = normalize_identifier(f"us/usc/{identifier}")
    # The generation before the data (ADR-0078): the reader keys its release
    # memo on this response's header, so the header must not be newer than the
    # section it arrives on.
    generation = cache.generation
    resolved = _resolve_for(repository, path, release, date)
    wanted = negotiated_format(request, format, allowed=MACHINE_FORMATS)

    section = repository.get_section(path, resolved)
    if section is not None:
        return _section_response(request, section, resolved, wanted, generation, layers)

    def compute_toc() -> TocOut:
        toc = repository.get_toc(path, resolved)
        if toc is not None:
            return TocOut.of(toc, note=resolved.note)
        # The one 404 this site can diagnose. Reaching the reader matters as
        # much as reaching an API client: a bare "nothing here" reads as "this
        # provision was never enacted", and the truth is that it exists under a
        # different scheme. Raised inside `compute_toc`, so it is never stored.
        hint = _appendix_hint(path)
        detail = not_found(path, resolved)
        raise HTTPException(
            status_code=404, detail=f"{detail} — {hint}" if hint else detail
        )

    # `structure_nodes` is unversioned (ADR-0006), which is why a TOC can only
    # ever be `max-age=300` to browsers — but under the generation it can be
    # held server-side until something loads. `note` is in the key because two
    # requests can resolve to one release point with different notes.
    return cache.through(
        _TOC_PAYLOAD,
        "toc",
        (path, resolved.release.label, resolved.note or ""),
        compute_toc,
    )


def _section_response(
    request: Request,
    section: SectionResult,
    resolved: ResolvedRelease,
    wanted: str,
    generation: int,
    layers: LayersRepository,
) -> Response | SectionOut:
    note = served_note(section, resolved)
    # The layers published for this text (ADR-0102): a lookup in memory, no
    # query. The JSON answer names them, and a layer is not part of the hashed
    # content, so that answer's tag carries each layer's version: a caller
    # holding the answer from before a layer existed is sent the new one. The
    # XML is the same with or without a layer and keeps the hash alone.
    published = layers.available(section.content_hash) if wanted != "xml" else ()
    etag = '"' + ".".join([section.content_hash, *(ref.version for ref in published)]) + '"'
    headers = {
        # In the headers dict rather than on the injected `Response`, because a
        # handler that returns a `Response` of its own keeps only these.
        "X-Corpus-Generation": str(generation),
        # Content is immutable per (section text, release point): the same section
        # at the same release point can never change, so the hash of its content is
        # a true ETag (PLAN Day 6's cache-forever plan starts here).
        "ETag": etag,
        # JSON and XML still share this URL, so the ETag alone would let a cache
        # hand one caller the representation another asked for first.
        "Vary": "Accept",
        # …but only a *pinned* release point may be cached forever: an unpinned
        # request is answered from the newest ingested release point at or before
        # it, and that changes under the URL. See params.cache_control.
        "Cache-Control": cache_control(resolved),
        "X-Release-Point": section.release.label,
        "X-Served-From": section.served_from.label,
    }
    if section.release.caveat:
        headers["X-Release-Caveat"] = section.release.caveat

    if if_none_match(request, etag):
        # The caller already holds this text. 304 carries the validators and the
        # freshness, never a body (RFC 9110 §15.4.5).
        return Response(status_code=304, headers=headers)

    if wanted == "xml":
        # Exactly what the identifier names: the provision if one was asked for,
        # otherwise the whole section, verbatim USLM either way.
        fragment = (
            section.provision.xml
            if section.provision and section.provision.found and section.provision.xml
            else section.xml
        )
        return Response(
            content=fragment, media_type="application/xml; charset=utf-8", headers=headers
        )

    out = SectionOut.of(section, note=note, layers=published)
    return Response(
        content=out.model_dump_json(),
        media_type="application/json",
        headers=headers,
    )


def _resolve_for(
    repository: Repository, path: str, release: str | None, date: str | None
) -> ResolvedRelease:
    return resolve_release_or_404(
        repository,
        release=release,
        on_date=parse_date_param(date),
        title_num=title_num_from_identifier(path),
    )
