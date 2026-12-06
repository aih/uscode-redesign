"""Sending requests to the model and keeping what comes back.

The only module that imports the Anthropic SDK, and it does so when called, so
the rest of the package and its tests need neither the SDK nor a key. The key is
read from `LAYERS_ANTHROPIC_API_KEY` and from nowhere else: a variable named
`ANTHROPIC_API_KEY` would also change how Claude Code itself is billed on a
machine that runs it.

Every answer is stored under a digest of exactly what was sent, so a rebuild
that sends the same request makes no call. A batch that has been submitted is
written down beside the answers until its results are in, so a run that stops
waiting is continued by the next run of the same command: it sends nothing a
second time and reads the results of what the earlier run sent.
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


class Pending(RuntimeError):
    """Requests are with the model and the time to wait for them ran out."""

    def __init__(self, batches: list[str], requests: int) -> None:
        super().__init__(f"{requests} requests waiting on {', '.join(batches) or 'no open batch'}")
        self.batches = batches
        self.requests = requests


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
        self.put_key(digest(params), record)

    def put_key(self, key: str, record: dict[str, Any]) -> None:
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")

    # A submitted batch, until its results are stored: `open/{batch id}.json`
    # maps each request's custom id to its digest.

    def open_batches(self) -> dict[str, dict[str, str]]:
        found: dict[str, dict[str, str]] = {}
        for path in sorted((self.root / "open").glob("*.json")):
            found[path.stem] = json.loads(path.read_text(encoding="utf-8"))["requests"]
        return found

    def open_batch(self, batch_id: str, requests: dict[str, str]) -> None:
        path = self.root / "open" / f"{batch_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"id": batch_id, "requests": requests}, indent=1), encoding="utf-8")

    def close_batch(self, batch_id: str) -> None:
        (self.root / "open" / f"{batch_id}.json").unlink(missing_ok=True)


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


def _failure(batch_id: str, kind: str) -> dict[str, Any]:
    return {"via": f"batch {batch_id}", "failed": kind, "text": "", "usage": None}


def _collect(api: Any, store: Store, say: Callable[[str], None]) -> None:
    """Store the results of every open batch that has ended. A request that
    did not succeed gets a record that says so, which a later run reads as its
    answer."""
    for batch_id, customs in store.open_batches().items():
        state = api.messages.batches.retrieve(batch_id)
        if state.processing_status != "ended":
            say(f"  batch {batch_id}: {state.request_counts.processing} still processing")
            continue
        answered = set()
        for result in api.messages.batches.results(batch_id):
            key = customs.get(result.custom_id)
            if key is None:
                continue
            answered.add(result.custom_id)
            if result.result.type == "succeeded":
                store.put_key(key, _record(result.result.message, via=f"batch {batch_id}"))
            else:
                store.put_key(key, _failure(batch_id, result.result.type))
                say(f"  batch {batch_id}: a request {result.result.type}")
        for custom, key in customs.items():
            if custom not in answered:
                store.put_key(key, _failure(batch_id, "no result"))
        store.close_batch(batch_id)
        say(f"  batch {batch_id}: ended, {len(answered)} results")


def run(
    requests: dict[str, dict[str, Any]],
    store: Store,
    *,
    batch: bool = True,
    poll: float = 30.0,
    wait: float | None = None,
    say: Callable[[str], None] = print,
) -> dict[str, dict[str, Any]]:
    """Answer every request, from the store where it holds one and from the
    model otherwise. `requests` maps an id of the caller's to the parameters.

    A batch is waited for up to `wait` seconds, without limit when `wait` is
    `None`. When the time runs out with requests unanswered, `Pending` is
    raised and the batch stays open: the next call collects it."""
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

    keys = {name: digest(params) for name, params in pending.items()}
    sent = {key for customs in store.open_batches().values() for key in customs.values()}
    new = {key[:40]: name for name, key in keys.items() if key not in sent}
    if new:
        created = api.messages.batches.create(
            requests=[{"custom_id": custom, "params": pending[name]} for custom, name in new.items()]
        )
        store.open_batch(created.id, {custom: keys[name] for custom, name in new.items()})
        say(f"  batch {created.id}: {len(new)} requests")

    deadline = None if wait is None else time.monotonic() + wait
    while True:
        _collect(api, store, say)
        for name in list(pending):
            stored = store.get(pending[name])
            if stored is not None:
                answers[name] = stored
                del pending[name]
        if not pending:
            return answers
        open_now = store.open_batches()
        if not any(keys[name] in customs.values() for name in pending for customs in open_now.values()):
            # Nothing open holds what is still unanswered: send it again.
            return {**answers, **run(pending, store, batch=batch, poll=poll, wait=_left(deadline), say=say)}
        left = _left(deadline)
        if left is not None and left <= 0:
            raise Pending(sorted(open_now), len(pending))
        time.sleep(poll if left is None else min(poll, left))


def _left(deadline: float | None) -> float | None:
    return None if deadline is None else max(0.0, deadline - time.monotonic())
