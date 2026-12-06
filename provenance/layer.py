"""The layer file, `usc-layer/1` (ADR-0101).

One JSON document per section version. Its spans tile the section's text
stream: joined in order, their `t` members are the stream, character for
character. `validate` holds a layer to that and to the rest of the format;
`canonical` and `gzip_bytes` give the one byte form a layer is stored in, so
the same layer always has the same digest.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
from typing import Any

from ingest.records import utf16_length

FORMAT = "usc-layer/1"
LAYER = "sources"

KINDS = ("enacted", "amendment", "editorial", "editorial-under-law", "open")
BASES = ("credit", "note", "footnote", "statute", "form")
SOURCE_KINDS = ("law", "editors")
TEXT_KINDS = ("gpo", "ocr", "none")
MEMBERS = frozenset(
    {
        "format",
        "layer",
        "identifier",
        "citation",
        "content_hash",
        "release",
        "text_length",
        "text_sha256",
        "sources",
        "refs",
        "blocks",
        "spans",
        "built",
    }
)


def canonical(layer: dict[str, Any]) -> bytes:
    """Sorted keys, no optional whitespace, UTF-8, one trailing newline."""
    return (
        json.dumps(layer, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def gzip_bytes(data: bytes) -> bytes:
    """gzip with no timestamp and no file name, so equal input is equal output."""
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", compresslevel=9, mtime=0, filename="") as out:
        out.write(data)
    return buffer.getvalue()


def text_of(layer: dict[str, Any]) -> str:
    return "".join(span["t"] for span in layer["spans"])


def text_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate(layer: dict[str, Any], stream: str | None = None) -> list[str]:
    """Every way `layer` departs from the format, as sentences. Empty when it
    conforms. With `stream`, also that the spans are that text exactly."""
    problems: list[str] = []

    def need(condition: bool, message: str) -> None:
        if not condition:
            problems.append(message)

    unknown = set(layer) - MEMBERS
    need(not unknown, f"unknown members {sorted(unknown)}")
    need(layer.get("format") == FORMAT, f"format is not {FORMAT!r}")
    need(layer.get("layer") == LAYER, f"layer is not {LAYER!r}")
    for key in ("identifier", "citation", "content_hash", "release", "text_sha256"):
        need(isinstance(layer.get(key), str) and bool(layer.get(key)), f"{key} is missing")
    need(isinstance(layer.get("text_length"), int), "text_length is missing")
    for key in ("sources", "blocks", "spans"):
        need(isinstance(layer.get(key), list), f"{key} is not a list")
    need(isinstance(layer.get("refs"), dict), "refs is not an object")
    need(isinstance(layer.get("built"), dict), "built is not an object")
    if problems:
        return problems

    sources: dict[str, dict[str, Any]] = {}
    for source in layer["sources"]:
        identifier = source.get("id")
        need(isinstance(identifier, str) and bool(identifier), "a source has no id")
        need(identifier not in sources, f"source {identifier!r} is listed twice")
        need(source.get("kind") in SOURCE_KINDS, f"source {identifier!r} has kind {source.get('kind')!r}")
        need(isinstance(source.get("label"), str) and bool(source.get("label")), f"source {identifier!r} has no label")
        if source.get("kind") == "law":
            need(source.get("text") in TEXT_KINDS, f"source {identifier!r} has text {source.get('text')!r}")
        sources[str(identifier)] = source

    refs = layer["refs"]
    for key, ref in refs.items():
        body = ref.get("text")
        need(isinstance(body, str) and bool(body), f"ref {key!r} has no text")
        kind = ref.get("kind")
        need(kind in ("note", "footnote"), f"ref {key!r} has kind {kind!r}")
        if kind == "note":
            need(key == f"N{ref.get('note')}.{ref.get('p')}", f"ref {key!r} is not note {ref.get('note')!r}, paragraph {ref.get('p')!r}")
            need(
                isinstance(body, str) and ref.get("sha256") == text_digest(body),
                f"ref {key!r} has a sha256 that is not the digest of its text",
            )
        elif kind == "footnote":
            need(re.fullmatch(r"F[0-9]+", key) is not None, f"ref {key!r} is not named as a footnote")

    text = text_of(layer)
    previous: tuple[Any, ...] | None = None
    for number, span in enumerate(layer["spans"]):
        where = f"span {number}"
        need(isinstance(span.get("t"), str) and span.get("t") != "", f"{where} has no text")
        kind = span.get("k")
        need(kind in KINDS, f"{where} has kind {kind!r}")
        need(span.get("b") in BASES, f"{where} has basis {span.get('b')!r}")
        source = span.get("s")
        if kind == "open":
            need(source is None, f"{where} is open and names a source")
        else:
            need(source in sources, f"{where} names source {source!r}, which is not listed")
            if source in sources:
                is_editors = sources[source]["kind"] == "editors"
                need(not (kind == "editorial" and not is_editors), f"{where} is editorial and its source is a law")
                need(not (kind in ("enacted", "amendment") and is_editors), f"{where} is {kind} and its source is the editors")
        for member in ("ref", "sic"):
            if member in span:
                need(span[member] in refs, f"{where} points to {span[member]!r}, which is not in refs")
        if span.get("b") in ("note", "footnote"):
            need("ref" in span, f"{where} rests on a {span.get('b')} and names none")
        unknown = set(span) - {"t", "s", "k", "b", "ref", "orig", "sic"}
        need(not unknown, f"{where} has unknown members {sorted(unknown)}")
        shape = tuple((key, span.get(key)) for key in ("s", "k", "b", "ref", "orig", "sic"))
        need(shape != previous, f"{where} repeats the span before it and should be joined to it")
        previous = shape

    need(layer["text_length"] == utf16_length(text), "text_length is not the length of the spans")
    need(layer["text_sha256"] == text_digest(text), "text_sha256 is not the digest of the spans")
    if stream is not None:
        need(text == stream, "the spans are not the section's text stream")

    length = layer["text_length"]
    before = 0
    for block in layer["blocks"]:
        identifier = block.get("id")
        need(isinstance(identifier, str) and bool(identifier), "a block has no id")
        offset, count = block.get("o"), block.get("n")
        if isinstance(offset, int):
            need(offset >= before, f"block {identifier!r} is out of document order")
            before = offset
        need(
            isinstance(offset, int) and isinstance(count, int) and 0 <= offset and offset + count <= length,
            f"block {identifier!r} lies outside the text",
        )
    need(bool(layer["blocks"]) and layer["blocks"][0].get("id") == layer["identifier"], "the first block is not the section")

    return problems
