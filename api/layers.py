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
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from api.routes import _limit_pinned
from api.schemas import ErrorOut, LayerSetOut, LayersOut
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
from storage import LayerObject, title_num_from_identifier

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

_HASH = re.compile(r"[0-9a-f]{64}")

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
