# ADR-0102 — Layer files: published in sets, copied to the box, served at `/api/v1/layers`

**Status:** accepted (2026-12-06); sections 3 and 7 amended by ADR-0103, which gives the sync more
than one source and switches the Sources view on

**Related:** ADR-0101 (the layer file), ADR-0007 (the content hash), ADR-0013 (the S3 mirror),
ADR-0018 (cache policy), ADR-0029 (per-caller limits), ADR-0034 (a feature built and switched off),
ADR-0038 (the demo video's path from S3 to the box), ADR-0088 (the shared budget for pinned lookups).

## Context

ADR-0101 defines a layer: one JSON document for one section version, named by the section's
`content_hash`. This decides where layer files are kept, how they reach the site, and how the API
serves them.

The files are kept in S3 and not in Git. A section page loads no layer until a reader asks for one.
The feature can be removed without touching the rest of the site, and another site can use the
files without this one.

## Decision

### 1. The stored layout

Under `s3://uscode-mirror-dreamproit/usc/layers/v1/`:

| Key | Content |
|---|---|
| `objects/{layer}/{aa}/{content_hash}.{version}.json.gz` | One layer file in its one byte form (ADR-0101). `{aa}` is the first two characters of the hash. `{version}` is the first 16 hexadecimal digits of the file's SHA-256. |
| `sets/{set-id}/manifest.json.gz` | `usc-layer-set/1`: `id`, `title`, `layer`, and `members`, each `{layer, identifier, citation, content_hash, release, key, sha256, bytes}`. Same byte form as a layer. |

A second build of one section version has another digest and so another key. No object is written
over.

A **set** is the sections built and published together, such as one chapter. A set id is 1 to 64
characters of `a-z`, `0-9`, `.`, `_` and `-`, starting with a letter or digit.
`provenance.publish.write_set` validates every layer of a set and writes the objects and the
manifest under a directory in this layout. `python -m provenance publish --set ID` runs it over the
layers a run passed.

The manifests are the index: a site that holds the prefix and nothing else finds every layer by
`identifier` or `content_hash` in them.

### 2. A set is published by its descriptor

`provenance/sets/{set-id}.json` gains a `published` member when the set is published:
`{manifest, sha256, sections, bytes, built}`. `sha256` is the digest of the manifest's bytes, and
the manifest carries the digest of each object. A commit names every byte of the sets it publishes.
A descriptor with no `published` member publishes nothing.

### 3. The sync

`deploy/layers-sync.sh` runs during a deploy and calls `deploy/layers_sync.py` (standard library
only) with the directory `$DATA_ROOT/layers` and the S3 prefix. For each descriptor in the checkout
that publishes a set it

1. checks the manifest on disk against the descriptor's digest, and fetches it when it is missing
   or differs;
2. checks each object the manifest names against its digest, and fetches the ones that are missing
   or differ;
3. checks what it fetched, and deletes a fetched file that is not the file its digest names.

A set whose every file matches is **live**. `live.json` is then replaced with
`{"sets": [{"id", "sha256"}]}`, the live sets and their manifests' digests, by a rename, and only
when its content changes. A set that could not be made whole is left out and the script exits 1.
The deploy continues.

`--stage ID` fetches a set by id with no descriptor and leaves it out of `live.json`: a **staged**
set. `--from` takes a directory in place of an S3 prefix. With no published set the script reads no
bucket.

### 4. The store

`storage/layers.py` has the `LayersRepository` protocol: `available(content_hash)`,
`get(name, content_hash, set_id=None)` and `sets()`. `DirectoryLayers` reads the directory named by
`LAYERS_DIR`. With `LAYERS_DIR` unset the store is `NoLayers` and the site has no layers.

`DirectoryLayers` keeps the live sets' members in memory. It looks at `live.json` at most every
five seconds and reads the manifests again when that file's time or size has changed. A manifest is
read as live only when its bytes have the digest `live.json` gives. A staged set's manifest is read
when a request names the set. A manifest member is kept only when its `key` is the key its layer,
hash and digest give, so a manifest names no file outside the directory.

`get` reads the file and compares its SHA-256 with the manifest's on every call. A file that
differs is not served. Where two live sets hold a layer for one section version, the set whose id
sorts last supplies it.

The store makes no database query and does not parse a layer.

### 5. The routes

`api/layers.py`, mounted in `main.py`:

| Route | Answer |
|---|---|
| `GET /api/v1/layers` | `{kinds, sets}`: every set on disk with `id`, `title`, `layer`, `sections` and `live`, live ones first |
| `GET /api/v1/layers/{name}/version/{content_hash}` | the layer file for that text. No database query. |
| `GET /api/v1/layers/{name}/us/usc/{identifier}` | the layer for the section the identifier names, resolved as `/api/v1/us/usc/…` resolves it, with `?release=` and `?date=` |

Both file routes take `?set=`, which reads from the named set, live or staged, in place of the live
sets, and `?v=`, a layer version.

The body is the published gzip bytes with `Content-Encoding: gzip` when the request accepts gzip,
and the decompressed bytes otherwise. `ETag` is the file's SHA-256. `X-Layer-Version` and
`X-Layer-Set` name the version and the set. `Cache-Control` is `immutable` when the address names
the text and the version served: the hash form, or the identifier form with a pinned release
point, with `?v=` equal to the layer's version. Otherwise it is `public, max-age=300`.

Both file routes share a per-caller limiter, `layers`: a burst of 60 and 2 a second. The identifier
form with `?release=` or `?date=` also draws on ADR-0088's shared budget.

### 6. The section answer

`SectionOut` gains `layers`: one `{name, version, href}` for each layer the live sets hold for the
section's `content_hash`, and an empty list otherwise. `href` is the hash form with `?v=`. The
lookup is in memory.

The JSON answer's `ETag` is the content hash, followed by `.` and each listed layer's version. With
no layer it is the content hash, as before. The XML answer's `ETag` does not change.

### 7. The reader

`frontend/src/lib/features.ts` has `SOURCES_ENABLED = false` and `Section` has an optional
`layers`. No page reads either.

### 8. Removal

The feature is `api/layers.py`, `storage/layers.py`, the router's line in `main.py`, the `layers`
member of `SectionOut` and its use in `_section_response`, `LayersDep` in `params.py`,
`layers_dir` in `db/config.py`, the sync step in `deploy/deploy-on-box.sh`, and the mount and
`LAYERS_DIR` in `docker-compose.prod.yml`. Unsetting `LAYERS_DIR` turns it off without a change to
the code.

## Consequences

- A section answer at a pinned release point is cached without limit (ADR-0018). A client that
  holds one from before a layer was published learns of the layer when it next fetches the answer.
- The `href` in an answer cached before a rebuild still names the text. It is answered with the
  layer now live and `max-age=300`, since its `?v=` is the earlier version.
- A set becomes live at a deploy, and a merge to `main` deploys. Publishing a set is a commit that
  adds `published` to its descriptor, after the set's files are under the S3 prefix.
- The index is per process. Each API process reads `live.json` for itself.
- A staged set is served to anyone who names it. Its id is not a secret.
- The rule for an object's key is written in the publisher, the sync script and the store, which
  do not import each other. `tests/test_layers.py` holds the three equal.
- The bucket's versioning and the replication rule on `usc/layers/` are the backup. The box's role
  reads the bucket and cannot delete from it.

## Verification

`tests/test_layers.py`: the publisher's layout and byte reproducibility; the store over live and
staged sets, a changed file, a manifest with a key outside the directory, a second build beside a
live one; the sync from a directory, a second run that fetches nothing, a damaged file, a set whose
files are not the published ones, a staged set; the routes with no database (bytes, encoding,
`ETag`, `304`, cache policy, `?set=`, `404`, the limiter); and over the loaded corpus the section
answer's `layers` and `ETag` and the identifier form.

```
uv run pytest tests/test_layers.py
python3 deploy/layers_sync.py --root /tmp/layers --from data/layers/publish
```
