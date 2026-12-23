# ADR-0135 — The collector reads several sections at once

**Status:** accepted (2026-12-23). Amends ADR-0105's collector and ADR-0131.

**Related:** ADR-0101 (the collector), ADR-0105 (its retries), ADR-0131 (a token and a pause for
a host that knows the caller); the Statutes at Large site's ADR-0038 and ADR-0041 (its tokens).

## Context

The collector read one section at a time and sent one request at a time. A section of Title 54
is one request to the Code site. A section of Title 42 after chapter 7 took about 3 seconds with
the token of ADR-0131, most of it requests to the Statutes at Large site, each waiting for the
one before it. Titles 16, 33, 43 and 25 are about 8,150 sections.

The Statutes at Large site's entry for this build's collector is `uscode-layers-2`, raised from
scale 10 to scale 50 (statutes-at-large pull request 51): 6,000 requests for text in a burst and
50 a second.

## Decision

1. **`--at-once N` reads N sections at the same time.** `collect`, `sizes` and `run` take it;
   the default is 1. `packets_for` in `provenance/__main__.py` gives each section to one of N
   threads, and the packets come back in the order the set lists them. Each thread reads its
   section as before, one request after another, so N requests are out at once. A run that reads
   the cache alone (`--offline`) reads one section at a time.
2. **The threads share one `Fetcher`.** A lock guards its counts and its record of what it has
   read.
3. **The pause is between the starts of two requests to a host**, whichever threads send them:
   one second, or the `delay` `LAYERS_API_TOKENS` gives the host. Before this ADR the pause ran
   from the end of one request.
4. **An address two threads ask for at the same time is fetched once.** Each address has a lock,
   and the thread that waits reads the cached answer.
5. **An answer is written beside its place in the cache and moved there**, so a run that is
   stopped leaves no part of an answer under an address.
6. **A section that cannot be read stops the run with its error**, and the sections not yet
   started are not read.

## Consequences

- With `--at-once 4`, a `delay` of 0.1 for the Statutes at Large site and one second for the
  Code site, the collector sends at most ten requests a second to the first and one a second to
  the second. A section is one request to the Code site where the set lists it by identifier, so
  the run reads at most one section a second.
- With no token and the default pause, N threads send what one thread sent: one request a second
  to each host.
- `deploy/layers-build.sh` does not pass `--at-once` and reads one section at a time.
- The retries of ADR-0105 are each thread's own. A thread that waits out a `Retry-After` does
  not hold the others.
