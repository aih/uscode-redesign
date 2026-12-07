"""A polite, cached GET for the two sites the collector reads.

One request a second to each host, a descriptive User-Agent with no personal
detail in it, and every answer kept on disk under its URL's hash so a rebuild
fetches nothing twice. A 404 is an answer and is cached like one. `refresh`
names the addresses whose answers change, the Code's: each is asked for again
once, and the cached answer replaced.

A request that gets no answer (a dropped connection, a timeout) or one of
`TRANSIENT` (429, 500, 502, 503, 504) is tried again, four times in all,
after the time the site's `Retry-After` names or the next of `BACKOFF`. When
every try fails the fetch raises `FetchError`, and nothing is cached for that
address.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

USER_AGENT = "uscode-layers/0.1 (+https://uscode.linkedlegislation.org/app/guide)"


TRANSIENT = frozenset({429, 500, 502, 503, 504})
"""Statuses that say the site could not answer now. None is kept as an answer."""

BACKOFF = (2.0, 10.0, 30.0)
"""Seconds before the second, third and fourth try. There is one try more
than there are waits."""

LONGEST_WAIT = 120.0
"""The most a `Retry-After` is honoured for."""


class NotCached(RuntimeError):
    """An offline fetcher was asked for a URL it does not hold."""


class FetchError(RuntimeError):
    """A URL that gave no answer to keep, after every try."""


def _retry_after(value: str | None) -> float | None:
    """A `Retry-After` header in seconds. The date form is not read."""
    try:
        seconds = float(value) if value is not None else None
    except ValueError:
        return None
    return seconds if seconds is not None and seconds >= 0 else None


@dataclass(frozen=True)
class Response:
    url: str
    status: int
    body: Any
    """The parsed JSON body, or `None` when the answer was not JSON."""

    cached: bool


class Fetcher:
    """GET JSON through an on-disk cache, and with `text` a body that is not
    JSON. `offline=True` never touches the network. A URL that begins with
    one of `refresh` is fetched once whatever the cache holds."""

    def __init__(
        self,
        cache_dir: Path,
        *,
        delay: float = 1.0,
        offline: bool = False,
        refresh: tuple[str, ...] = (),
        backoff: tuple[float, ...] = BACKOFF,
    ) -> None:
        self.cache_dir = cache_dir
        self.delay = delay
        self.offline = offline
        self.refresh = refresh
        self.backoff = backoff
        self._refreshed: set[str] = set()
        self._last: dict[str, float] = {}
        self.requests = 0

    def path_for(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def get(self, url: str) -> Response:
        return self._get(url, parse=True)

    def text(self, url: str) -> Response:
        """GET a body that is not JSON, a section's XML, through the same
        cache. The body is the text as served, or `None` where it is not
        UTF-8."""
        return self._get(url, parse=False)

    def _get(self, url: str, *, parse: bool) -> Response:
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
        status, body = self._fetch(url) if parse else self._fetch(url, parse=False)
        self._refreshed.add(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"url": url, "status": status, "body": body}, ensure_ascii=False),
            encoding="utf-8",
        )
        return Response(url, status, body, cached=False)

    def _fetch(self, url: str, *, parse: bool = True) -> tuple[int, Any]:
        tries = len(self.backoff) + 1
        problem = "no answer"
        for attempt in range(tries):
            status, raw, later = self._once(url)
            if status is not None and status not in TRANSIENT:
                try:
                    body = raw.decode("utf-8")
                    return status, json.loads(body) if parse else body
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return status, None
            problem = "no answer" if status is None else f"answered {status}"
            if attempt + 1 < tries:
                time.sleep(min(later if later is not None else self.backoff[attempt], LONGEST_WAIT))
        raise FetchError(f"{url}: {problem}, {tries} tries")

    def _once(self, url: str) -> tuple[int | None, bytes, float | None]:
        """One request: the status and body, or no status where the site gave
        no answer, and the seconds a `Retry-After` names."""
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
                return answer.status, answer.read(), None
        except urllib.error.HTTPError as error:
            later = _retry_after(error.headers.get("Retry-After"))
            try:
                return error.code, error.read(), later
            except (http.client.HTTPException, OSError):
                return error.code, b"", later
        except (urllib.error.URLError, http.client.HTTPException, OSError):
            return None, b"", None
        finally:
            self._last[host] = time.monotonic()


def quote(base: str, path: str) -> str:
    """`base` + `path`, the path percent-encoded. A Code identifier can carry an
    EN DASH (`/us/usc/t42/s2000d–1`), which a URL cannot carry raw."""
    if not base.startswith("https://") and not base.startswith("http://localhost"):
        raise ValueError(f"refusing a base URL that is not https: {base!r}")
    return base.rstrip("/") + urllib.parse.quote(path, safe="/")
