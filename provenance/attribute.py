"""Step 2, attribute: the request that asks a model for one section's sources.

One request a section. The instructions are the same for every section and sit
first, so they are cached; the section's packet follows as the user turn; the
answer is JSON held to `ANSWER_SCHEMA`. Nothing here calls a model: `batches.py`
sends what this builds, and `check.py` reads what comes back.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from provenance.collect import Packet

MODEL = "claude-opus-5-6"
PROMPT = "attribute-5"
MAX_TOKENS = 32_000

PROMPTS = Path(__file__).resolve().parent / "prompts"
_METHOD = re.compile(r"\{(?:method|(method-\d+))\}")

BASES = ("credit", "note", "footnote", "statute", "form")
KINDS = ("amendment", "editorial", "editorial-under-law", "open")


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_TEXT = {"type": "string"}

ANSWER_SCHEMA: dict[str, Any] = _object(
    {
        "bases": {
            "type": "array",
            "items": _object(
                {
                    "at": _TEXT,
                    "source": _TEXT,
                    "basis": {"type": "string", "enum": list(BASES)},
                    "note": _TEXT,
                }
            ),
        },
        "marks": {
            "type": "array",
            "items": _object(
                {
                    "seg": _TEXT,
                    "quote": _TEXT,
                    "within": _TEXT,
                    "source": _TEXT,
                    "kind": {"type": "string", "enum": list(KINDS)},
                    "basis": {"type": "string", "enum": list(BASES)},
                    "note": _TEXT,
                    "orig": _TEXT,
                    "why": _TEXT,
                }
            ),
        },
        "errors": {
            "type": "array",
            "items": _object({"seg": _TEXT, "quote": _TEXT, "within": _TEXT, "ref": _TEXT}),
        },
        "differences": {
            "type": "array",
            "items": _object(
                {
                    "seg": _TEXT,
                    "quote": _TEXT,
                    "within": _TEXT,
                    "source": _TEXT,
                    "statute_reads": _TEXT,
                    "comment": _TEXT,
                }
            ),
        },
    }
)


@lru_cache(maxsize=None)
def prompt(name: str) -> str:
    """A prompt file with the shared method spliced in. The file's name carries
    its version, and a stored model answer is keyed by it."""
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")

    def method(match: re.Match[str]) -> str:
        # `{method}` is the first method; a later prompt names its own.
        return (PROMPTS / f"{match.group(1) or 'method-1'}.md").read_text(encoding="utf-8").strip()

    return _METHOD.sub(method, text).strip() + "\n"


def render(packet: Packet) -> str:
    """The packet as the model reads it."""
    section = packet.section
    part = packet.part
    lines: list[str] = [f"SECTION: {packet.citation}. {packet.heading}", f"Release point: {packet.release}", ""]
    segments = section.segments
    footnotes = section.footnotes
    if part is not None:
        # One part of a section asked in parts (ADR-0132): the part's own
        # segments and footnotes, and below, the notes and statute text that
        # may bear on it.
        lines += [f"PART {part.number} of {part.of}", part.says, ""]
        segments = tuple(s for s in segments if s.key in part.segments)
        footnotes = tuple(note for note in footnotes if any(f"[^{note.key}]" in s.view for s in segments))
    years = dict(part.years) if part is not None else {}
    lines.append("TEXT")
    lines += [f"{s.key} | {section.short(s.block)} | {s.view}" for s in segments]

    lines += ["", "FOOTNOTES"]
    lines += [f"{note.key} | {note.text}" for note in footnotes] or ["(none)"]

    lines += ["", "SOURCE CREDIT", packet.credit or "(none)"]

    lines += ["", "SOURCES"]
    for source in packet.sources:
        if source.kind == "editors":
            lines.append(f"{source.id} | {source.label}")
            continue
        parts = [source.id, source.label, source.enacted or "date not known"]
        if source.title:
            parts.append(source.title)
        parts.append("in the credit" if source.in_credit else "named in a note only")
        lines.append(" | ".join(parts))

    lines += ["", "NOTES"]
    headings_only: list[str] = []
    for note in packet.notes:
        if not note.paragraphs:
            continue  # a cross heading: "Editorial Notes"
        if not note.full:
            headings_only.append(f"{note.key} {note.heading or '(no heading)'}")
            continue
        lines.append(f"{note.key} | {note.heading or '(no heading)'}")
        for n, text in enumerate(note.paragraphs, 1):
            key = f"{note.key}.{n}"
            if part is not None and key in part.left_out:
                continue
            lines.append(f"{key} | [{years[key]}] {text}" if key in years else f"{key} | {text}")
    if headings_only:
        lines.append("Other notes, by heading only: " + "; ".join(headings_only))
    if len(lines) and lines[-1] == "NOTES":
        lines.append("(none)")

    lines += ["", "STATUTE TEXT"]
    any_text = False
    for source in packet.sources:
        for text in source.texts:
            if part is not None and (source.id, text.href) in part.texts_left_out:
                continue
            any_text = True
            if text.kind == "none":
                lines.append(f"{source.id} | {text.label} | none: {text.why}")
                continue
            cut = " | cut off after the first part" if text.truncated else ""
            lines.append(f"{source.id} | {text.label} | {text.kind}{cut}")
            lines.append(text.text)
            lines.append("---")
    if not any_text:
        lines.append("(none)")
    return "\n".join(lines).rstrip("-\n") + "\n"


_RELEASE = re.compile(r"^Release point: .*$", re.MULTILINE)


def at_release(request: dict[str, Any], label: str) -> dict[str, Any] | None:
    """`request` as it was for the section at release point `label`: the same
    parameters but for the line of the packet that names the release point
    (ADR-0122). `None` where the request has no such line or names `label`."""
    messages = request.get("messages") or []
    if not messages or not isinstance(messages[0].get("content"), str):
        return None
    content, found = _RELEASE.subn(f"Release point: {label}", messages[0]["content"], count=1)
    if not found or content == messages[0]["content"]:
        return None
    return {**request, "messages": [{**messages[0], "content": content}, *messages[1:]]}


def params(packet: Packet, *, model: str = MODEL, effort: str | None = None) -> dict[str, Any]:
    """The Messages API parameters for one section's attribution."""
    output: dict[str, Any] = {"format": {"type": "json_schema", "schema": ANSWER_SCHEMA}}
    if effort:
        output["effort"] = effort
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": [
            {"type": "text", "text": prompt(PROMPT), "cache_control": {"type": "ephemeral"}}
        ],
        "messages": [{"role": "user", "content": render(packet)}],
        "output_config": output,
    }


def revise_params(
    packet: Packet,
    previous: str,
    findings: list[str],
    *,
    model: str = MODEL,
    effort: str | None = None,
) -> dict[str, Any]:
    """A return to step 2: the same request with the earlier answer and what
    the checks, the review or a reader of the set found in it, as a single turn."""
    request = params(packet, model=model, effort=effort)
    listed = "\n".join(f"- {finding}" for finding in findings)
    request["messages"] = [
        {
            "role": "user",
            "content": (
                render(packet)
                + "\nPREVIOUS ANSWER\n"
                + previous.strip()
                + "\n\nFINDINGS\n"
                + listed
                + "\n\nAn earlier answer to this section is above, with what a check or a reviewer "
                "found in it. Return the complete answer again. Correct what a finding shows to be "
                "wrong, keep what the findings do not touch, and keep your answer where a finding "
                "is itself wrong under the method.\n"
            ),
        }
    ]
    return request
