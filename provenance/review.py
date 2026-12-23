"""Step 4, review: a second request that confirms or disputes each attribution.

The reviewer is given the same packet and, after it, the attribution as a list
of entries with ids. It answers with a verdict for every entry and with the
changes the notes state that the attribution does not show. `outcome` reads the
answer: a section is published when every entry is confirmed and nothing is
missed.

A section that a reader of the set returned can be reviewed with the reader's
findings (ADR-0121): the request then holds the findings after the attribution.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from provenance import attribute
from provenance.attribute import BASES, KINDS, MAX_TOKENS, MODEL, _TEXT, _object
from provenance.collect import Packet
from provenance.packet import fold, squeeze

PROMPT = "review-4"

REVIEW_SCHEMA: dict[str, Any] = _object(
    {
        "verdicts": {
            "type": "array",
            "items": _object(
                {
                    "id": _TEXT,
                    "verdict": {"type": "string", "enum": ["confirm", "dispute"]},
                    "reason": _TEXT,
                }
            ),
        },
        "missed": {
            "type": "array",
            "items": _object(
                {
                    "at": _TEXT,
                    "seg": _TEXT,
                    "quote": _TEXT,
                    "within": _TEXT,
                    "source": _TEXT,
                    "kind": {"type": "string", "enum": ["base", *KINDS]},
                    "basis": {"type": "string", "enum": list(BASES)},
                    "note": _TEXT,
                    "orig": _TEXT,
                    "why": _TEXT,
                }
            ),
        },
    }
)


def _words(entry: dict[str, Any]) -> str:
    """The words an entry is about, and where the answer gave `within`, the
    run that says which occurrence of them it means: the one `within` ends
    with where it holds the words more than once (ADR-0124)."""
    words = repr(entry["quote"])
    within = entry.get("within")
    if within and fold(squeeze(within)).count(fold(squeeze(entry["quote"]))) > 1:
        words += f" (the occurrence that ends {within!r})"
    elif within:
        words += f" (the occurrence within {within!r})"
    return words


def render_entries(entries: list[dict[str, Any]]) -> str:
    lines = ["ATTRIBUTION"]
    for entry in entries:
        basis = entry.get("basis", "")
        if entry.get("ref"):
            basis = f"{basis} {entry['ref']}".strip()
        if entry["type"] == "base":
            lines.append(f"{entry['id']} | base | {entry['at']} | {entry['source']} | {basis}")
        elif entry["type"] == "mark":
            orig = f" | orig {entry['orig']!r}" if entry.get("orig") else ""
            why = f" | why {entry['why']!r}" if entry.get("why") else ""
            lines.append(
                f"{entry['id']} | mark | {entry['seg']} | {_words(entry)} | "
                f"{entry['source'] or '(open)'} | {entry['kind']} | {basis}{orig}{why}"
            )
        else:
            lines.append(f"{entry['id']} | error | {entry['seg']} | {_words(entry)} | {entry['ref']}")
    return "\n".join(lines) + "\n"


#: What a request says before a reader's findings (ADR-0121).
FINDINGS = (
    "A READER'S FINDINGS\n"
    "A reader of the set sent this section back with the findings below, and the attribution above "
    "answers them. Where a finding gives a note or an Act's text in this request as its reason, read "
    "that note or text: if it says what the finding says, the finding settles the point, for an entry "
    "and for words that carry no mark alike. Dispute such an entry, or list such words as missed, only "
    "where a note or a statute text in this request contradicts the finding, and name it in your reason.\n"
)


def render_findings(findings: list[str]) -> str:
    """The part of a request that follows the attribution when the review
    reads what a reader of the set found."""
    return "\n" + FINDINGS + "".join(f"- {text}\n" for text in findings)


def params(
    packet: Packet,
    entries: list[dict[str, Any]],
    *,
    model: str = MODEL,
    effort: str | None = None,
    findings: list[str] | None = None,
) -> dict[str, Any]:
    """The review request of an attribution. With `findings`, a reader's
    findings follow the attribution; without them the request is the packet
    and the entries alone."""
    output: dict[str, Any] = {"format": {"type": "json_schema", "schema": REVIEW_SCHEMA}}
    if effort:
        output["effort"] = effort
    content = attribute.render(packet) + "\n" + render_entries(entries)
    if findings:
        content += render_findings(findings)
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": [
            {"type": "text", "text": attribute.prompt(PROMPT), "cache_control": {"type": "ephemeral"}}
        ],
        "messages": [{"role": "user", "content": content}],
        "output_config": output,
    }


@dataclass
class Outcome:
    confirmed: int = 0
    disputed: list[dict[str, Any]] = field(default_factory=list)
    unanswered: list[str] = field(default_factory=list)
    missed: list[dict[str, Any]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not (self.disputed or self.unanswered or self.missed)


def outcome(entries: list[dict[str, Any]], answer: dict[str, Any]) -> Outcome:
    verdicts = {v.get("id"): v for v in answer.get("verdicts", [])}
    result = Outcome(missed=list(answer.get("missed", [])))
    for entry in entries:
        verdict = verdicts.get(entry["id"])
        if verdict is None:
            result.unanswered.append(entry["id"])
        elif verdict.get("verdict") == "confirm":
            result.confirmed += 1
        else:
            result.disputed.append({"id": entry["id"], "reason": verdict.get("reason", "")})
    return result
