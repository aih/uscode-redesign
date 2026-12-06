"""Sending requests to the model and keeping what comes back.

The only module that imports the Anthropic SDK, and it does so when called, so
the rest of the package and its tests need neither the SDK nor a key. The key is
read from `LAYERS_ANTHROPIC_API_KEY` and from nowhere else: a variable named
`ANTHROPIC_API_KEY` would also change how Claude Code itself is billed on a
machine that runs it.

Every answer is stored under a digest of exactly what was sent, so a rebuild
that sends the same request makes no call.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Callable

KEY_VARIABLE = "LAYERS_ANTHROPIC_API_KEY"


class NoKey(RuntimeError):
    pass


def have_key() -> bool:
    return bool(os.environ.get(KEY_VARIABLE))


def client() -> Any:
    key = os.environ.get(KEY_VARIABLE)
    if not key:
        raise NoKey(f"{KEY_VARIABLE} is not set")
    import anthropic

    return anthropic.Anthropic(api_key=key)


def digest(params: dict[str, Any]) -> str:
    """The identity of a request: its parameters, canonically."""
    return hashlib.sha256(
        json.dumps(params, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


class Store:
    """Model answers on disk, one file a request, named by the request's digest."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, params: dict[str, Any]) -> dict[str, Any] | None:
        path = self.path(digest(params))
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def put(self, params: dict[str, Any], record: dict[str, Any]) -> None:
        path = self.path(digest(params))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")


def _record(message: Any, *, via: str) -> dict[str, Any]:
    usage = message.usage
    return {
        "via": via,
        "model": message.model,
        "stop_reason": message.stop_reason,
        "text": next((block.text for block in message.content if block.type == "text"), ""),
        "usage": {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", 0) or 0,
            "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", 0) or 0,
        },
    }


def count_tokens(params: dict[str, Any]) -> int:
    """The input tokens of one request, counted by the API for its model. The
    answer's schema is counted with it: the API bills it as input."""
    counted = {key: params[key] for key in ("model", "system", "messages", "output_config") if key in params}
    answer = client().messages.count_tokens(**counted)
    return int(answer.input_tokens)


def run(
    requests: dict[str, dict[str, Any]],
    store: Store,
    *,
    batch: bool = True,
    poll: float = 30.0,
    say: Callable[[str], None] = print,
) -> dict[str, dict[str, Any]]:
    """Answer every request, from the store where it holds one and from the
    model otherwise. `requests` maps an id of the caller's to the parameters."""
    answers: dict[str, dict[str, Any]] = {}
    pending: dict[str, dict[str, Any]] = {}
    for name, params in requests.items():
        stored = store.get(params)
        if stored is not None:
            answers[name] = {**stored, "stored": True}
        else:
            pending[name] = params
    if not pending:
        return answers

    api = client()
    if not batch:
        for name, params in pending.items():
            # Streamed, so a long answer is not cut off by an idle connection.
            with api.messages.stream(**params) as stream:
                message = stream.get_final_message()
            record = _record(message, via="direct")
            store.put(params, record)
            answers[name] = record
            say(f"  {name}: {record['stop_reason']}, {record['usage']['output_tokens']} output tokens")
        return answers

    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    by_custom = {digest(params)[:40]: name for name, params in pending.items()}
    created = api.messages.batches.create(
        requests=[
            Request(custom_id=custom, params=MessageCreateParamsNonStreaming(**pending[name]))
            for custom, name in by_custom.items()
        ]
    )
    say(f"  batch {created.id}: {len(pending)} requests")
    while True:
        state = api.messages.batches.retrieve(created.id)
        if state.processing_status == "ended":
            break
        say(f"  batch {created.id}: {state.request_counts.processing} still processing")
        time.sleep(poll)
    for result in api.messages.batches.results(created.id):
        name = by_custom.get(result.custom_id)
        if name is None:
            continue
        if result.result.type == "succeeded":
            record = _record(result.result.message, via=f"batch {created.id}")
            store.put(pending[name], record)
            answers[name] = record
        else:
            answers[name] = {"via": f"batch {created.id}", "failed": result.result.type, "text": "", "usage": None}
            say(f"  {name}: {result.result.type}")
    return answers
