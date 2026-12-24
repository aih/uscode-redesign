"""Layer files over HTTP: `/api/v1/layers` (ADR-0102).

A layer is data laid over a section's text: `sources` says which Act each
passage comes from (ADR-0101). The file is served as it was published, gzip
bytes and all. Everything here reads through `LayersRepository`, which reads a
directory on local disk; the one route that takes an identifier also asks the
`Repository` which text the identifier names at the release point.

Removing the feature removes this module, its line in `main.py`, and the
`layers` field of the section answer.
"""

from __future__ import annotations

import gzip
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import TypeAdapter

from api.cache import ResponseCacheDep
from api.routes import _limit_pinned
from api.schemas import (
    EarlierLayerOut,
    ErrorOut,
    LayerCoverageOut,
    LayerCoverageRowOut,
    LayerRefOut,
    LayerSetOut,
    LayersOut,
    LayerTitleCountsOut,
    LayerTitleCoverageOut,
    ReleaseOut,
)
from params import (
    IMMUTABLE,
    REVALIDATE,
    DateParam,
    LayersDep,
    ReleaseParam,
    RepositoryDep,
    cache_control,
    if_none_match,
    normalize_identifier,
    not_found,
    parse_date_param,
    public_cache,
    rate_limit,
    resolve_release_or_404,
)
from storage import (
    LayerMember,
    LayerObject,
    LayerRef,
    LayersRepository,
    Repository,
    SectionText,
    title_num_from_identifier,
)

router = APIRouter(
    prefix="/api/v1/layers",
    tags=["layers"],
    dependencies=[Depends(public_cache)],
)

_limit_layers = rate_limit("layers", capacity=60, per_second=2.0)
"""ADR-0029, sized for a person. The reader's page asks for a layer from the
browser, once, when someone turns a view on, so the budget is one reader's: a
burst of 60 section views and two a second after it. An answer is a read of a
file of a few kilobytes."""

_limit_coverage = rate_limit("layer-coverage", capacity=120, per_second=10.0)
"""ADR-0029, sized for a server: the reader's pages at `/app/sources` ask for
coverage from the frontend's one address for every reader (`params.py`, cost 2),
as its classification pages ask for theirs."""

_HASH = re.compile(r"[0-9a-f]{64}")
_LAYER = re.compile(r"[a-z][a-z0-9-]{0,31}")
_TITLE = re.compile(r"[0-9]{1,3}[a-z]?")

#: The states a section in force is in for one kind of layer, and `without`,
#: which a request may filter by: every state but `current`.
CURRENT, LAPSED, NONE, WITHOUT = "current", "lapsed", "none", "without"

_COVERAGE_PAYLOAD: TypeAdapter[LayerCoverageOut] = TypeAdapter(LayerCoverageOut)

SetParam = Annotated[
    str | None,
    Query(
        alias="set",
        description="Read the layer from this set, live or staged, instead of "
        "from the live sets.",
        examples=["t20-ch38"],
    ),
]
VersionParam = Annotated[
    str | None,
    Query(
        alias="v",
        description="The layer's version, from a section answer's `layers`. An "
        "answer whose layer has this version may be cached without limit.",
    ),
]

_FILE_RESPONSES: dict[int | str, dict[str, object]] = {
    200: {"content": {"application/json": {}}, "description": "A `usc-layer/1` document."},
    404: {"model": ErrorOut},
}


@router.get("", response_model=LayersOut, summary="The layer sets on this site")
def list_layers(layers: LayersDep) -> LayersOut:
    """Every set whose files this site holds, live ones first.

    A set is a group of sections whose layers were built and published
    together. A live set's layers are named in the `layers` member of a section
    answer. A staged set's are served only to a request that names it with
    `?set=`.
    """
    sets = layers.sets()
    return LayersOut(
        kinds=sorted({info.layer for info in sets if info.layer}),
        sets=[LayerSetOut.of(info) for info in sets],
    )


# Before the routes that take a layer's name, so that no layer is named `sets`.
@router.get(
    "/sets/{set_id}/{kind}",
    dependencies=[Depends(_limit_layers)],
    summary="A set's manifest, or the report of its build",
    response_model=None,
    responses={
        200: {"content": {"application/json": {}}, "description": "The file as published."},
        404: {"model": ErrorOut},
    },
)
def set_file(set_id: str, kind: str, request: Request, layers: LayersDep) -> Response:
    """`manifest` is the set's `usc-layer-set/1` document: each member's
    identifier, citation, release point, the hash of the text it lies over,
    and the key, size and SHA-256 of its file. `report` is what the run that
    built the set recorded: which sections passed and which were held, and the
    tokens and cost of each. A set built by hand has no report.

    The set may be live or staged. The `ETag` is the file's SHA-256, which for
    the manifest is the `sha256` of the set in `/api/v1/layers`.
    """
    found = layers.set_file(set_id, kind)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no {kind} for a set {set_id!r} on this site")
    return _published(request, found.data, found.sha256, {"Cache-Control": REVALIDATE, "X-Layer-Set": found.set_id})


@router.get(
    "/{name}/coverage",
    response_model=LayerCoverageOut,
    dependencies=[Depends(_limit_coverage)],
    summary="How many sections of each title have a layer",
    responses={404: {"model": ErrorOut}},
)
def coverage(
    name: str, repository: RepositoryDep, layers: LayersDep, cache: ResponseCacheDep
) -> LayerCoverageOut:
    """For each title, at the newest release point it is loaded at: the
    sections in force, and how many of them have a layer `name` for their text
    there.

    A layer lies over one text of a section. A section is `current` when a
    live set holds a layer for the text it has at that release point, `lapsed`
    when a live set holds one for another text of it and none for this one,
    and `none` when no live set names it. A section in force is one with no
    `status`.
    """
    _known(name, layers)
    return cache.through(
        _COVERAGE_PAYLOAD,
        "layer-coverage",
        (name, layers.state()),
        lambda: _coverage(name, repository, layers),
    )


@router.get(
    "/{name}/coverage/{title_num}",
    response_model=LayerTitleCoverageOut,
    dependencies=[Depends(_limit_coverage)],
    summary="The sections of a title, and whether each has a layer",
    responses={404: {"model": ErrorOut}},
)
def title_coverage(
    name: str,
    title_num: str,
    repository: RepositoryDep,
    layers: LayersDep,
    state: Annotated[
        Literal["current", "lapsed", "none", "without"] | None,
        Query(
            description="Only the rows in this state. `without` is every row that "
            "is not `current`.",
        ),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> LayerTitleCoverageOut:
    """The sections in force of one title at the newest release point it is
    loaded at, in reading order, each with the hash of its text and the state
    of its layer `name`.

    A `current` row names its layer and the set that supplies it. A `lapsed`
    row lists the layers live sets hold for other texts of the section, each
    with the release point it was built over.
    """
    _known(name, layers)
    number = title_num.lower()
    held = repository.title_sections(number) if _TITLE.fullmatch(number) else None
    if held is None:
        raise HTTPException(status_code=404, detail=f"no title {title_num!r} is loaded on this site")
    rows = _states(name, held.sections, layers)
    counts = _count(rows)
    matched = [
        row
        for row in rows
        if state is None or row[1] == state or (state == WITHOUT and row[1] != CURRENT)
    ]
    return LayerTitleCoverageOut(
        layer=name,
        title=held.num,
        name=held.name,
        is_positive_law=held.is_positive_law,
        release=ReleaseOut.of(held.release),
        state=state,
        total=len(matched),
        limit=limit,
        offset=offset,
        rows=[_row(*row) for row in matched[offset : offset + limit]],
        **counts,
    )


@router.get(
    "/{name}/version/{content_hash}",
    dependencies=[Depends(_limit_layers)],
    summary="A layer by the hash of the text it lies over",
    response_model=None,
    responses=_FILE_RESPONSES,
)
def layer_by_hash(
    name: str,
    content_hash: str,
    request: Request,
    layers: LayersDep,
    set_id: SetParam = None,
    version: VersionParam = None,
) -> Response:
    """The layer `name` for the section text whose `content_hash` this is.

    `content_hash` is the member of that name in a section answer, and the
    answer's `layers` member gives this address with the layer's version. The
    route reads a file and makes no database query.
    """
    if not _HASH.fullmatch(content_hash):
        raise HTTPException(status_code=404, detail=f"{content_hash!r} is not a content hash")
    found = layers.get(name, content_hash, set_id=set_id)
    if found is None:
        raise HTTPException(status_code=404, detail=_missing(name, content_hash, set_id))
    return _file_response(request, found, pinned=True, version=version)


@router.get(
    "/{name}/us/usc/{identifier:path}",
    # A pinned request also draws on the budget every outside caller shares
    # (ADR-0088), as the section route's does: it is the same lookup.
    dependencies=[Depends(_limit_layers), Depends(_limit_pinned)],
    summary="A section's layer by identifier",
    response_model=None,
    # 409 is an ambiguous `?release=` label, as on the section route.
    responses={**_FILE_RESPONSES, 409: {"model": ErrorOut}},
)
def layer_by_identifier(
    name: str,
    identifier: str,
    request: Request,
    repository: RepositoryDep,
    layers: LayersDep,
    release: ReleaseParam = None,
    date: DateParam = None,
    set_id: SetParam = None,
    version: VersionParam = None,
) -> Response:
    """The layer `name` for the section an identifier names at a release point.

    The identifier is resolved as `/api/v1/us/usc/…` resolves it, so a
    provision's identifier answers with its section's layer. A layer lies over
    one text: a section whose text has changed since its layer was built has
    none until it is rebuilt, and the answer is 404.
    """
    path = normalize_identifier(f"us/usc/{identifier}")
    resolved = resolve_release_or_404(
        repository,
        release=release,
        on_date=parse_date_param(date),
        title_num=title_num_from_identifier(path),
    )
    section = repository.get_section(path, resolved)
    if section is None:
        raise HTTPException(status_code=404, detail=not_found(path, resolved))
    found = layers.get(name, section.content_hash, set_id=set_id)
    if found is None:
        raise HTTPException(
            status_code=404, detail=_missing(name, section.content_hash, set_id, section.identifier)
        )
    response = _file_response(
        request, found, pinned=cache_control(resolved) == IMMUTABLE, version=version
    )
    response.headers["X-Release-Point"] = section.release.label
    response.headers["X-Served-From"] = section.served_from.label
    return response


_State = tuple[SectionText, str, LayerRef | None, tuple[LayerMember, ...]]


def _known(name: str, layers: LayersRepository) -> None:
    """404 for a kind of layer no live set on this site holds."""
    if not _LAYER.fullmatch(name) or not layers.members(name):
        raise HTTPException(status_code=404, detail=f"no live set on this site holds a {name!r} layer")


def _states(
    name: str, sections: tuple[SectionText, ...], layers: LayersRepository
) -> list[_State]:
    """Each section in force with its state, the layer for its text and the
    layers for its other texts.

    `current` is decided as a section answer decides it, by the hash of the
    text alone (`LayersRepository.available`); the other two by the
    identifiers the live manifests name.
    """
    named = layers.members(name)
    found: list[_State] = []
    for section in sections:
        if section.status is not None:
            continue
        ref = next(
            (ref for ref in layers.available(section.content_hash) if ref.name == name), None
        )
        earlier = tuple(
            member
            for member in named.get(section.identifier, ())
            if member.content_hash != section.content_hash
        )
        state = CURRENT if ref is not None else LAPSED if earlier else NONE
        found.append((section, state, ref, earlier))
    return found


def _count(rows: list[_State]) -> dict[str, int]:
    counts = {CURRENT: 0, LAPSED: 0, NONE: 0}
    for row in rows:
        counts[row[1]] += 1
    return {"sections": len(rows), **counts}


def _row(
    section: SectionText, state: str, ref: LayerRef | None, earlier: tuple[LayerMember, ...]
) -> LayerCoverageRowOut:
    return LayerCoverageRowOut(
        identifier=section.identifier,
        num=section.num,
        heading=section.heading,
        content_hash=section.content_hash,
        first_release=section.first_release,
        state=state,
        layer=LayerRefOut.of(ref, section.content_hash) if ref is not None else None,
        set=ref.set_id if ref is not None else None,
        earlier=[EarlierLayerOut.of(member) for member in earlier],
    )


def _coverage(name: str, repository: Repository, layers: LayersRepository) -> LayerCoverageOut:
    titles: list[LayerTitleCountsOut] = []
    for title in repository.list_titles():
        held = repository.title_sections(title.num)
        if held is None:
            continue
        counts = _count(_states(name, held.sections, layers))
        if not counts["sections"]:
            continue
        titles.append(
            LayerTitleCountsOut(
                title=held.num,
                name=held.name,
                is_positive_law=held.is_positive_law,
                release=held.release.label,
                href=f"/api/v1/layers/{name}/coverage/{held.num}",
                **counts,
            )
        )
    return LayerCoverageOut(
        layer=name,
        titles=titles,
        **{key: sum(getattr(title, key) for title in titles) for key in ("sections", CURRENT, LAPSED, NONE)},
    )


def _missing(name: str, content_hash: str, set_id: str | None, identifier: str | None = None) -> str:
    what = f"{identifier} (text {content_hash[:12]}…)" if identifier else f"text {content_hash[:12]}…"
    where = f"set {set_id!r}" if set_id else "the live sets"
    return f"no {name!r} layer for {what} in {where}"


def _file_response(
    request: Request, found: LayerObject, *, pinned: bool, version: str | None
) -> Response:
    """The file as published. `immutable` only when the address names both the
    text and this version of its layer: a rebuilt layer has another version."""
    return _published(
        request,
        found.data,
        found.sha256,
        {
            "Cache-Control": IMMUTABLE if pinned and version == found.version else REVALIDATE,
            "X-Layer-Version": found.version,
            "X-Layer-Set": found.set_id,
        },
    )


def _published(request: Request, data: bytes, sha256: str, headers: dict[str, str]) -> Response:
    """A published gzip file as the body, with its SHA-256 as the `ETag`."""
    etag = f'"{sha256}"'
    headers = {"ETag": etag, "Vary": "Accept-Encoding", **headers}
    if if_none_match(request, etag):
        return Response(status_code=304, headers=headers)
    if "gzip" in request.headers.get("accept-encoding", "").lower():
        headers["Content-Encoding"] = "gzip"
        return Response(content=data, media_type="application/json", headers=headers)
    return Response(content=gzip.decompress(data), media_type="application/json", headers=headers)
