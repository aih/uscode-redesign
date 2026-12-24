---
layout: ../../layouts/GuideLayout.astro
title: The API
order: 8
summary: The same answers as JSON or as the source XML, at the same addresses, for anyone who would rather ask a program than a browser.
covers:
  routes: ["/app/docs"]
  adrs: [29, 32, 57, 73, 84, 88, 96, 102, 105]
---

Everything the reader shows comes from a public API at `/api/v1`. The reader calls the same routes
any caller can. The full reference — every route, every parameter, generated from the live
schema — is at [API documentation](/app/docs), with an interactive "try it" version at `/docs` and
a reference layout at `/redoc`.

```scenario
id: api-reference-in-site
title: The API reference renders inside the site
steps:
  - goto: /app/docs
  - expect: { selector: "main", contains: "/api/v1" }
```

## The shape of it

| Route | Answers |
|---|---|
| `/api/v1/us/usc/{identifier}` | a provision, section or table-of-contents node |
| `/api/v1/us/usc/?id={guid}` | the provision that guid pins |
| `/api/v1/sections/{identifier}/neighbors` | previous and next in reading order |
| `/api/v1/sections/{identifier}/versions` | the release points at which the text changed, each with its date; with `?from=&to=`, whether it changed between two dates |
| `/api/v1/sections/{identifier}/diff?from=&to=` | a redline between two of them |
| `/api/v1/search?q=` | keyword search: also `?sort=`, `?limit=`, `?offset=`, `?release=`, `?date=` |
| `/api/v1/citation?q=` | a citation in any accepted written form, resolved to an identifier |
| `/api/v1/labels?identifier=&identifier=` | the num and heading of up to 100 identifiers at once |
| `/api/v1/releases`, `/api/v1/titles` | the release points, and the titles held |
| `/api/v1/layers` | the sets of layers this site holds |
| `/api/v1/layers/{name}/us/usc/{identifier}` | a layer over a section's text, by the section's identifier |
| `/api/v1/layers/{name}/version/{content_hash}` | the same layer, by the hash of the text it lies over |
| `/api/v1/layers/sets/{id}/manifest`, `/api/v1/layers/sets/{id}/report` | a set's members, and the report of the run that built it |
| `/api/v1/layers/{name}/coverage` | for each title, the sections in force and how many have a layer of that name |
| `/api/v1/layers/{name}/coverage/{title}` | a title's sections in force, each with the state of its layer: also `?state=`, `?limit=`, `?offset=` |
| `/api/v1/status` | how current this mirror is, and when it last checked |

`?release=` and `?date=` work exactly as they do in the reader, and `?format=xml` returns the
**source USLM verbatim** — the OLRC's own markup for that section, unmodified.

On `/api/v1/sections/{identifier}/diff`, `?guids=` takes `strip` or `keep` and defaults to `strip`.
`@id` guids are regenerated at every release point whether or not the text changed, so `strip`
removes them before comparing and the ops describe what the section says. `keep` compares the two
fragments as stored, and its ops reassemble either side byte for byte. The response carries the
`guids` field naming which it did.

On `/api/v1/search`, `?sort=` takes `relevance`, `citation` or `recent`; `?limit=` is 1 to 100 and
defaults to 20; `?offset=` runs to 1000.

On `/api/v1/sections/{identifier}/versions`, every entry carries `first_release` and
`last_release` — the release point its text first appeared at and the newest one publishing it,
each with its `currency_date`. `?from=` and `?to=` take dates in `YYYY-MM-DD` or `MM/DD/YYYY`
form; each resolves to the newest release point on or before it. `?to=` defaults to today and
needs a `?from=`; a `?to=` before its `?from=` is a `422`. With a window, the response carries
`window`: each end's `date`, the `release` it resolved to, whether the section `exists` there and
the `served_from` release point with its `note` and `caveat`; `changed`; `change_kinds`, the
kinds that arrived inside the window; and `diff`, the guid-stripped ops. `versions` is then the
entries in force in the window. A window before the section existed at either date is a `404`
naming the release point it is first published at.

```scenario
id: api-versions-window
title: The versions route answers whether a section changed between two dates
steps:
  - goto: /api/v1/sections/us/usc/t16/s2201/versions?from=2026-06-12&to=2026-07-12
  - expect: { selector: "body", contains: "\"changed\":true" }
```

## Layers

A layer is a JSON document of data laid over one section's text. The `sources` layer divides the
text into spans and gives, for each span, the Act the words come from and the note or footnote of
the Code that says so. Its `spans` carry the text in order: every span's `t`, joined, is the
section's text outside the source credit and the notes. The format is `usc-layer/1`; its JSON
Schema is `provenance/schema/usc-layer-1.schema.json` in the site's repository.

A section answer has a `layers` member: one entry for each layer published for that text, with
its `name`, its `version` and the `href` to fetch it from. The member is an empty list for a
section with no layer. A layer belongs to one text, identified by the section answer's
`content_hash`. When a section's text changes, the layer for the earlier text stays at its own
address and the new text has no layer until one is built for it.

`/api/v1/layers/{name}/us/usc/{identifier}` takes `?release=` and `?date=` as the section route
does, and answers `404` when the text the identifier names there has no layer of that name. The
`href` in a section answer is the second form, which names the text by its hash and carries the
layer's version as `?v=`.

Layers are published in sets. `/api/v1/layers` lists the sets on the site and says which are
live. A live set's layers appear in section answers. A set that is not live is served only to a
request that names it with `?set=` and the set's `id`.

Each set in that list has the SHA-256 of its manifest file as `sha256`, and the addresses of its
`manifest` and its `report`. The manifest lists the set's members: each section's identifier,
citation and release point, the hash of the text its layer lies over, and the key, size and
SHA-256 of the layer file. The report is what the run that built the set recorded: the sections
that passed and the ones that were held, with the reason for each held section, and the tokens and
cost of each. `report` is `null` for a set attributed by hand, and its address answers `404`.

```scenario
id: api-layers
title: The layers route lists the layer sets
steps:
  - goto: /api/v1/layers
  - expect: { selector: "body", contains: "\"sets\"" }
```

```scenario
id: api-layer-set
title: A set's manifest lists its members
steps:
  - goto: /api/v1/layers/sets/demo-hand/manifest
  - expect: { selector: "body", contains: "\"members\"" }
  - expect: { selector: "body", contains: "/us/usc/t16/s1241" }
```

`/api/v1/layers/{name}/coverage` compares the sections in force with the live sets. A section in
force is one with no `status`. Each title is read at the newest release point the site holds it
at, which the title's entry names as `release`. An entry counts the title's `sections` in three
states:

| State | A section in force |
|---|---|
| `current` | with a layer for the text it has at that release point |
| `lapsed` | with a layer for another text of the section, and none for this one |
| `none` | that no live set names |

The answer has the same four counts over all titles. A title with no section in force is left
out.

`/api/v1/layers/{name}/coverage/{title}` lists a title's sections in force in the title's order.
A row has the section's `identifier`, `num` and `heading`, the `content_hash` of its text, the
earliest release point the site holds the section at as `first_release`, and its `state`. A
`current` row has
the `layer` entry a section answer carries and the `set` that supplies it. A `lapsed` row has
`earlier`: each layer the live sets hold for another text of the section, with its `set`, the
`release` it was built at, its `content_hash`, its `version` and its `href`. `?state=` takes
`current`, `lapsed`, `none`, or `without` for the last two together. `?limit=` is at most 2,000
and 200 when omitted, and `total` is the number of rows the request matches. Both routes answer
`404` for a layer name no live set holds, and the second for a title the site does not hold.

```scenario
id: api-layer-coverage
title: The coverage route counts a title's sections with sources
steps:
  - goto: /api/v1/layers/sources/coverage
  - expect: { selector: "body", contains: "\"current\"" }
  - goto: /api/v1/layers/sources/coverage/16?state=current&limit=1
  - expect: { selector: "body", contains: "\"state\":\"current\"" }
```

There are also routes for accounts, watchlists and per-account settings —
`/api/v1/auth/*`, `/api/v1/watchlists*`, `/api/v1/settings`. Accounts are switched off in the
reader, which is a decision about the reader: these routes still work for a caller that addresses
them directly. See [Accounts and watchlists](/app/guide/07-accounts).

```scenario
id: api-json
title: The same address answers a program with JSON
steps:
  - goto: /api/v1/us/usc/t16/s45f?release=119-99
  - expect: { selector: "body", contains: "/us/usc/t16/s45f" }
```

## The citation URL from a script

`/us/usc/t16/s45f` redirects rather than answering, and where it sends you depends on what you say
you accept. From `curl`, ask for JSON and follow the redirect:

```
curl -L -H 'Accept: application/json' https://uscode.linkedlegislation.org/us/usc/t16/s45f
```

Without `-L` you get the 307 itself; without the `Accept` header you get whatever the default is
for your client, which for a browser is the reader.

## Notes for developers

**Caching.** A response to a request that pinned a release point is immutable and safe to cache
forever. A response without one, or one resolved by `?date=`, carries a short revalidation window
instead. A layer is immutable at an address that names both its text and its version: the `href`
in a section answer, or the identifier form with a pinned release point and `?v=`. The `ETag` of
a section answer that lists layers is the content hash followed by each layer's version.

**Rate limits.** These routes are throttled per caller. Each is a token bucket — a burst up to the
capacity, refilled at a sustained rate:

| Route | Burst | Sustained |
|---|---|---|
| `/api/v1/search` | 120 | 10 a second |
| `/api/v1/citation` | 120 | 10 a second |
| `/api/v1/labels` | 300 | 30 a second |
| `/api/v1/layers/{name}/…`, `/api/v1/layers/sets/…` | 60 | 2 a second |
| `/api/v1/layers/{name}/coverage`, `/api/v1/layers/{name}/coverage/{title}` | 120 | 10 a second |
| `/api/v1/sections/{identifier}/diff` | 5 | 1 every 5 seconds |
| `/api/v1/sections/{identifier}/versions?from=` | 5 | 1 every 5 seconds — the diff's bucket; the plain timeline is not limited |
| `POST /api/v1/auth/signup` | 10 | 30 an hour |

Over the limit you get a `429` with a `Retry-After` header saying how long to wait.
`POST /api/v1/auth/login` is throttled by failure count instead: five failures for one email
address, or fifty from one caller, and further attempts answer `429`.

**API tokens.** A caller the site has issued a token to sends it as
`Authorization: Bearer <token>`. Each per-caller budget above is then counted for the token
rather than for the address it comes from, and multiplied by the token's scale, typically 10 or
20. A token holder does not draw on the shared budget for pinned lookups described below. A token
the site does not recognise is answered `401`. Tokens are issued by the site's operator.

**When the API is busy.** Past 64 requests in flight the API answers `503` without queueing the
request. This is separate from the per-caller limits above: a `429` means you asked too often, a
`503` means the site as a whole is at capacity. Retry after a moment.

**A shared budget for pinned lookups.** Beyond the per-caller limits, requests that pin a release
point — `?release=`, `?date=`, or `?id=` — draw on one budget shared by every caller outside the
site: a burst of 120, refilled at 6 a second. Over it, `429` with `Retry-After`. Requests for the
current text of a section are not counted against it.

**Automated crawling.** `robots.txt` is `Disallow: /`, apart from a few landing pages it allows
Googlebot and Bingbot (none of them under `/api/v1`). An agent that identifies itself as a crawler
gets `403` on every path. Scripted use of `/api/v1` is not affected — the block is on self-declared
crawlers, not on programmatic callers.

**The reader needs cookies; the API does not.** Pages under `/app` are served only to a client that
carries the site's cookie. A browser gets it on its first visit, from a page that says *Checking
your browser* and reloads itself once. A client with no cookie store gets `403` there. `/api/v1`,
the citation URL at `/us/usc/…`, and `robots.txt` are served without it.

**`HEAD` is not routed.** Every `/api/v1` route is registered for its own method alone, so a `HEAD`
request answers `405`.
