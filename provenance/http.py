"""A polite, cached GET for the two sites the collector reads.

One request a second to each host, a descriptive User-Agent with no personal
detail in it, and every answer kept on disk under its URL's hash so a rebuild
fetches nothing twice. A 404 is an answer and is cached like one. `refresh`
names the addresses whose answers change, the Code's: each is asked for again
once, and the cached answer replaced.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

USER_AGENT = "uscode-layers/0.1 (+https://uscode.linkedlegislation.org/app/guide)"


class NotCached(RuntimeError):
    """An offline fetcher was asked for a URL it does not hold."""


@dataclass(frozen=True)
class Response:
    url: str
    status: int
    body: Any
    """The parsed JSON body, or `None` when the answer was not JSON."""

    cached: bool


class Fetcher:
    """GET JSON through an on-disk cache. `offline=True` never touches the
    network. A URL that begins with one of `refresh` is fetched once whatever
    the cache holds."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        delay: float = 1.0,
        offline: bool = False,
        refresh: tuple[str, ...] = (),
    ) -> None:
        self.cache_dir = cache_dir
        self.delay = delay
        self.offline = offline
        self.refresh = refresh
        self._refreshed: set[str] = set()
        self._last: dict[str, float] = {}
        self.requests = 0

    def path_for(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def get(self, url: str) -> Response:
        path = self.path_for(url)
        again = (
            bool(self.refresh)
            and not self.offline
            and url not in self._refreshed
            and url.startswith(self.refresh)
        )
        if path.exists() and not again:
            stored = json.loads(path.read_text(encoding="utf-8"))
            return Response(url, stored["status"], stored["body"], cached=True)
        if self.offline:
            raise NotCached(url)
        status, body = self._fetch(url)
        self._refreshed.add(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"url": url, "status": status, "body": body}, ensure_ascii=False),
            encoding="utf-8",
        )
        return Response(url, status, body, cached=False)

    def _fetch(self, url: str) -> tuple[int, Any]:
        host = urllib.parse.urlsplit(url).netloc
        wait = self._last.get(host, 0.0) + self.delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
        )
        self.requests += 1
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310 - https only, see quote()
                status, raw = answer.status, answer.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        finally:
            self._last[host] = time.monotonic()
        try:
            return status, json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return status, None


def quote(base: str, path: str) -> str:
    """`base` + `path`, the path percent-encoded. A Code identifier can carry an
    EN DASH (`/us/usc/t42/s2000d–1`), which a URL cannot carry raw."""
    if not base.startswith("https://") and not base.startswith("http://localhost"):
        raise ValueError(f"refusing a base URL that is not https: {base!r}")
    return base.rstrip("/") + urllib.parse.quote(path, safe="/")
