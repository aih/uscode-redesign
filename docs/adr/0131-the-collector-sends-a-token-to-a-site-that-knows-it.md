# ADR-0131 — The collector sends a token to a site that knows it

**Status:** accepted (2026-12-23). Amends ADR-0105's collector.

**Related:** ADR-0096 (API tokens on this site), ADR-0105 (the collector's retries); the Statutes
at Large site's ADR-0038 and ADR-0041 (its tokens, and their digests in `api-tokens.json`).

## Context

`provenance.http.Fetcher` waits one second between requests to a host. The Statutes at Large
site allows a caller it does not know one request a second for a section's text, and 94% of the
collector's requests go there: the 177 sections of 42 U.S.C. chapter 85 took 21 minutes to
collect, and the 3,676 sections left in Title 42 would take about seven hours. Both sites multiply
a known caller's budget by the `scale` of its token.

## Decision

1. **`LAYERS_API_TOKENS` names the hosts that know the caller.** It is JSON, a host to its
   settings: `{"statutes.linkedlegislation.org": {"token": "…", "delay": 0.1}}`. `token` is sent
   as `Authorization: Bearer` to that host and to no other, over HTTPS only. `delay` is the pause
   between requests to that host, in place of the fetcher's one second.
   `provenance.http.known_callers` reads it, and a `Fetcher` takes the same mapping as `callers`.
2. **The variable is unset by default**, and the fetcher then behaves as before. A token is never
   written to the cache, a request file, a report or a log.
3. **A 401 or 403 from a host that was sent a token is no answer for the address.** The fetcher
   raises `FetchError` and caches nothing.
4. **The token for the Statutes at Large site is the entry `uscode-layers` in that site's
   `api-tokens.json`**, scale 10 (statutes-at-large PR 49). The token itself is kept by whoever
   runs a build.

## Consequences

- With the token and a pause of 0.1 second the collector's limit is the site's answer time.
- The cache is keyed by address, so answers read with and without a token are the same entries.
- A 401 or 403 from a host that was sent a token raises `FetchError` and is not cached: the
  run stops at that address, and a run with a working token reads it again.
