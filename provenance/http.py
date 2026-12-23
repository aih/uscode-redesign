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

A site that knows the caller gives it a larger budget. `LAYERS_API_TOKENS` is
JSON that maps a host to `{"token": …, "delay": …}`: the token goes to that host
alone as `Authorization: Bearer`, and `delay` is the seconds between requests
to it in place of the fetcher's own.

A fetcher is shared by the threads that collect several sections at once
(ADR-0135). The pause is between the starts of two requests to a host,
whichever threads send them. An address two threads ask for at the same time
is fetched once, and the second reads the cached answer.

One failure is kept as an answer. An address that answers 500 at every try,
on a site that then answers 200 for the last address this run read from it,
is the site failing on that address and not the site being down: its 500 is
cached and returned, and `Fetcher.failed` lists it.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import threading
import os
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


def known_callers(setting: str | None = None) -> dict[str, tuple[str | None, float | None]]:
    """`LAYERS_API_TOKENS` by host: the bearer token the host is sent and the
    seconds between requests to it, each `None` where the setting gives none."""
    setting = os.environ.get("LAYERS_API_TOKENS", "") if setting is None else setting
    if not setting.strip():
        return {}
    callers: dict[str, tuple[str | None, float | None]] = {}
    for host, entry in json.loads(setting).items():
        delay = entry.get("delay")
        callers[host] = (entry.get("token") or None, None if delay is None else float(delay))
    return callers


class NotCached(RuntimeError):
    """An offline fetcher was asked for a URL it does not hold."""


class FetchError(RuntimeError):
    """A URL that gave no answer to keep, after every try. `statuses` are
    what the site gave at each try, None where it gave no answer."""

    def __init__(self, message: str, statuses: tuple[int | None, ...] = ()) -> None:
        super().__init__(message)
        self.statuses = statuses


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
        callers: dict[str, tuple[str | None, float | None]] | None = None,
    ) -> None:
        self.cache_dir = cache_dir
        self.delay = delay
        self.callers = known_callers() if callers is None else callers
        self.offline = offline
        self.refresh = refresh
        self.backoff = backoff
        self._refreshed: set[str] = set()
        self._slot: dict[str, float] = {}
        """By host, when the next request to it may start."""
        self._answered: dict[str, str] = {}
        self._lock = threading.Lock()
        self._reading: dict[str, threading.Lock] = {}
        """A lock for each address asked for, held while it is read."""
        self.requests = 0
        self.failed: dict[str, None] = {}
        """The addresses read in this run that are kept with a 500."""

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
        with self._lock:
            reading = self._reading.setdefault(url, threading.Lock())
        with reading:
            return self._read(url, parse=parse)

    def _read(self, url: str, *, parse: bool) -> Response:
        path = self.path_for(url)
        with self._lock:
            again = (
                bool(self.refresh)
                and not self.offline
                and url not in self._refreshed
                and url.startswith(self.refresh)
            )
        if path.exists() and not again:
            stored = json.loads(path.read_text(encoding="utf-8"))
            self._note(url, stored["status"])
            return Response(url, stored["status"], stored["body"], cached=True)
        if self.offline:
            raise NotCached(url)
        try:
            status, body = self._fetch(url) if parse else self._fetch(url, parse=False)
        except FetchError as error:
            if set(error.statuses) != {500} or not self._answers(url):
                raise
            status, body = 500, None
        self._note(url, status)
        with self._lock:
            self._refreshed.add(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Written beside its place and moved there, so a run that is stopped
        # leaves no part of an answer under the address.
        scratch = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.part")
        scratch.write_text(
            json.dumps({"url": url, "status": status, "body": body}, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(scratch, path)
        return Response(url, status, body, cached=False)

    def _note(self, url: str, status: int) -> None:
        with self._lock:
            if status == 200:
                self._answered[urllib.parse.urlsplit(url).netloc] = url
            elif status == 500:
                self.failed[url] = None

    def _answers(self, url: str) -> bool:
        """Whether the site that failed on `url` answers now: the last address
        of that host this run read a 200 for, from the cache or the site, is
        asked for once more. False where the run has read none."""
        with self._lock:
            known = self._answered.get(urllib.parse.urlsplit(url).netloc)
        return known is not None and known != url and self._once(known)[0] == 200

    def _fetch(self, url: str, *, parse: bool = True) -> tuple[int, Any]:
        tries = len(self.backoff) + 1
        problem = "no answer"
        statuses: list[int | None] = []
        for attempt in range(tries):
            status, raw, later = self._once(url)
            statuses.append(status)
            if status in (401, 403) and self.callers.get(urllib.parse.urlsplit(url).netloc, (None, None))[0]:
                # The site refused the caller's token: nothing about the address, and not an answer to keep.
                raise FetchError(f"{url}: answered {status} to the caller's token", (status,))
            if status is not None and status not in TRANSIENT:
                try:
                    body = raw.decode("utf-8")
                    return status, json.loads(body) if parse else body
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return status, None
            problem = "no answer" if status is None else f"answered {status}"
            if attempt + 1 < tries:
                time.sleep(min(later if later is not None else self.backoff[attempt], LONGEST_WAIT))
        raise FetchError(f"{url}: {problem}, {tries} tries", tuple(statuses))

    def _once(self, url: str) -> tuple[int | None, bytes, float | None]:
        """One request: the status and body, or no status where the site gave
        no answer, and the seconds a `Retry-After` names. It starts at least
        the host's pause after the last request to that host started."""
        host = urllib.parse.urlsplit(url).netloc
        token, pace = self.callers.get(host, (None, None))
        with self._lock:
            now = time.monotonic()
            start = max(now, self._slot.get(host, 0.0))
            self._slot[host] = start + (self.delay if pace is None else pace)
            self.requests += 1
        if start > now:
            time.sleep(start - now)
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if token and url.startswith("https://"):
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(url, headers=headers)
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


def quote(base: str, path: str) -> str:
    """`base` + `path`, the path percent-encoded. A Code identifier can carry an
    EN DASH (`/us/usc/t42/s2000d–1`), which a URL cannot carry raw."""
    if not base.startswith("https://") and not base.startswith("http://localhost"):
        raise ValueError(f"refusing a base URL that is not https: {base!r}")
    return base.rstrip("/") + urllib.parse.quote(path, safe="/")
