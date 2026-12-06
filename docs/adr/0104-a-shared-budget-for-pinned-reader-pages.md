# ADR-0104 — A shared budget for pinned reader pages

**Status:** accepted (2026-12-06)

**Related:** ADR-0029 (per-caller limits), ADR-0088 (the cookie gate), ADR-0100 (Cloudflare in
front), `global_rate_limit` in `params.py` (the API's shared budget on pinned routes).

## Context

From 23:00 UTC on 2026-11-30 reader pages served at the edge went from about 9,600 an hour to about
30,000. In one hour 28,627 of them carried one User-Agent (`Chrome/154.0.0.0` on Windows), from
residential networks in many countries, at most 15 requests from any address, past Cloudflare's
managed challenge and the cookie gate. A third of them named a release point. Reader 5xx reached
1,313 an hour: 503 at once (the API's `--limit-concurrency`, which the API's own metrics never
see), 500 after 5–13 seconds, and 504 at the edge's 30-second header timeout. A reader who passed
the challenge got one of those, for current law as much as for a pinned page.

ADR-0029's buckets are per caller and a caller here sends 15 requests an hour. The API has a shared
budget on pinned routes, but the reader's own server-side calls are exempt from it, so a crawl
through the reader never reaches it.

## Decision

1. `frontend/src/middleware.ts` keeps one token bucket, shared by every caller, for pinned reader
   pages: `/app/us/usc/…` with `?release=` or `?date=`, every `/app/diff/…`, and `/app/versions/…`
   with `?from=` (`lib/pinned.ts`). A request the per-caller limit already refused does not spend it.
2. The size is `USC_PINNED_BUDGET`, `burst/per-second`. `docker-compose.prod.yml` sets `120/2`, about
   7,200 an hour against the 3,000–4,000 an hour these pages drew before the crawl. Unset means no
   shared budget, which is how development, CI and `make shots` run.
3. A navigation shed this way renders `/app/429` with its own sentence and a link to the provision at
   the newest release point, and makes no API call: ADR-0065's way-back lookup would spend the API on
   every shed request.
4. In Cloudflare, a WAF custom rule blocks the crawler's User-Agent on `/app` (steps in the project
   thread of 2026-12-06; the dashboard is not in this repository).

## Consequences

- During a crawl, a person reading a pinned page shares a budget with the crawler and can get `429`.
  Pages that follow the newest release point stay outside it.
- The bucket is per process, like ADR-0029's.
- The Cloudflare rule also blocks a real reader whose browser sends that exact string. Every Windows
  Chrome 154 sends it.
- A crawler that changes its User-Agent passes the Cloudflare rule. The shared budget still holds.
