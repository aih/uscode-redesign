# ADR-0105 — A layer build on the box: a run that is continued, a staged set, and what a build stores

**Status:** accepted (2026-12-06)

**Related:** ADR-0101 (the layer and the pipeline), ADR-0102 (sets, the sync, the store, the
routes), ADR-0103 (the Sources view and staged sets by URL), ADR-0020 and ADR-0035 (the box),
ADR-0036 (the box's schedule as a file), ADR-0029 (per-caller limits).

## Context

ADR-0101's `python -m provenance run` sends a batch and waits for it in one process. ADR-0102's
`publish` writes a set in the stored layout, and nothing copies it to S3. This decides how a set is
built on the site's EC2 box, how a build survives the time a batch takes, what a build leaves in S3,
and how a set built there reaches its descriptor in Git.

## Decision

### 1. A run is continued by running it again

`provenance.batches.Store` keeps each submitted batch in `open/{batch id}.json` beside the stored
answers: the batch's requests, each custom id mapped to the digest of its parameters. `batches.run`
takes `wait`, the seconds it waits for a batch, without limit when it is `None`.

A call to `batches.run`:

1. answers from the store every request the store holds;
2. sends, as one batch, the requests that no open batch holds, and records the batch;
3. reads the results of every open batch that has ended, stores them and removes the batch's
   record;
4. returns when every request is answered, and raises `Pending` when the wait runs out first.

A request that did not succeed (`errored`, `expired`, `canceled`, or no result in an ended batch) is
stored as `{"failed": …}`. A later run reads that record as the request's answer and does not send
the request again. Deleting the record sends it again.

`python -m provenance run --wait SECONDS` passes the time that is left to each call and exits with
status 75 when a call raises `Pending`. Each step's requests are computed from the stored answers of
the step before, so the same command run again reaches the same requests, finds their batch open or
their answers stored, and goes on. A run that completes writes the layers and `report.json`. A run
that stops early writes neither.

`--count-stored` counts the usage of every answer a set is built from, whichever run received it.
The build passes it, so a set's report gives the tokens and cost of the set.

Requests are sent to the batch endpoint as plain dictionaries. `batches.py` imports the SDK in
`client()` alone.

### 2. The Code's answers are read again when a build starts

`provenance.http.Fetcher` takes `refresh`, a tuple of URL prefixes. A URL under one of them is
fetched once in a process whatever the cache holds, and the cached answer is replaced.
`run --refresh` names the Code's API. The statutes site's answers stay cached.

### 3. The work directory

`LAYERS_WORK_DIR` names the directory the commands keep their files in: `cache/`, `model/` with
`model/open/`, `sets/{id}/` and `publish/`. Without it the directory is `data/layers`, as before.
On the box `/app/data/layers` is the read-only mount the API serves from, so the build names
another.

### 4. `deploy/layers-build.sh`

```
bash deploy/layers-build.sh SET        start the build of one set, or continue it
bash deploy/layers-build.sh --resume   continue every build that has not finished
bash deploy/layers-build.sh --status   the builds in progress, built and stopped
```

A build runs these steps for a set whose descriptor is in the checkout:

| Step | Command |
|---|---|
| Run | `python -m provenance run --set SET --wait 1200 --count-stored`, with `--refresh` until a run has read every section |
| Publish | `python -m provenance publish --set SET` |
| Copy | `aws s3 sync` of `publish/objects`, `aws s3 cp` of `publish/sets/SET`, `aws s3 sync` of `model` without `model/open` |
| Stage | `bash deploy/layers-sync.sh --stage SET` |

The two `provenance` commands run in a one-off container: `docker compose -f
docker-compose.prod.yml run --rm --no-deps api uv run --frozen --group layers …`. The `layers`
dependency group is installed into that container and is not in the image. The container is given
`LAYERS_ANTHROPIC_API_KEY` by name from the script's environment, which reads it from `.env`,
`LAYERS_WORK_DIR=/work`, and `$DATA_ROOT/layers-build/run` mounted at `/work`. The copy and the
staging run on the host.

A run that exits 75 leaves the build open. Any other failure is counted, and the third in a row
moves the build to `stopped/`, where it stays until it is started by name. The script holds a lock,
so one build runs at a time. It refuses a set whose descriptor has `published`.

State is one file a build under `$DATA_ROOT/layers-build/state/`: `building/SET`, then `built/SET`
(the `published` record) or `stopped/SET`. Each build appends to `state/logs/SET.log`.

`/etc/cron.d/uscode` (`deploy/install-crons.sh`) runs `--resume` at minutes 7 and 37. With no build
open the script exits before it starts a container.

### 5. What a build stores in S3

Under `s3://uscode-mirror-dreamproit/usc/layers/v1/`, beside ADR-0102's two keys:

| Key | Content |
|---|---|
| `sets/{set-id}/report.json.gz` | The report of the run that built the set: sections passed and held, the reason each held section is held, and tokens and cost by step and by section. Same byte form as a layer. |
| `model/{aa}/{digest}.json` | One answer of the model, named by the digest of the request that drew it. |

`write_set` takes the report and names it in the manifest as `report`: `{key, sha256, bytes}`. The
manifest also gains `built`, the pipeline, prompt and model of its layers. Both members are
optional, and the format stays `usc-layer-set/1`. The set in `provenance/store` was written without
them and its bytes are unchanged.

`deploy/layers_sync.py` checks and fetches a report the manifest names as it does a member, and a
published set whose report cannot be had is not live. A report's key is fixed by the set's id.

### 6. A set's manifest and report are served

| Route | Answer |
|---|---|
| `/api/v1/layers` | Each set gains `sha256` (the SHA-256 of its manifest file), `manifest` and `report` (the addresses below, `report` null when the set has none). |
| `/api/v1/layers/sets/{id}/manifest` | The set's manifest as published. |
| `/api/v1/layers/sets/{id}/report` | The report of the set's build as published, `404` when the set has none. |

Both file routes serve a live or a staged set, compare the file with its digest on every read, carry
the digest as the `ETag`, and share the layer routes' rate limit. They are registered before the
routes that take a layer's name.

### 7. `python -m provenance record`

`record --set ID [--site URL] [--report PATH] [--write]` reads the set from a site that holds it,
live or staged. The record's `sha256` is the one the site lists for the manifest file. `sections`,
`bytes` and `built` are the manifest's. `--write` puts the record in the descriptor as `published`,
and `--report` writes the build's report to a file.

A set's path to the site is then: a commit adds its descriptor; the box builds and stages it; a
second commit, written with `record`, adds `published`; the deploy of that commit makes the set
live.

### 8. Prompts

`attribute-2`, `review-2` and `method-2` (ADR-0101) are the prompts a build uses. The review's
entries show which occurrence of its words a mark is about.

## Consequences

- A build waits for at most `LAYERS_BUILD_WAIT` seconds in one process, 1,200 by default. A batch
  that takes longer is read by the cron run, up to 30 minutes after it ends.
- A deploy that changes a prompt while a build is open changes the build's requests. The next run
  sends them as new requests, and the answers to the earlier ones stay in the store unused.
- The model's answers are in S3 under `usc/layers/`, so the replication rule for that prefix covers
  them. The build does not read them back: a work directory that is lost is rebuilt by asking the
  model again.
- The report of a build is public at the site's API.
- `/etc/cron.d/uscode` is written by `sudo bash deploy/install-crons.sh`, which a deploy does not
  run. Until it is run on the box, a build that is waiting is continued by hand with `--resume`.
- The one-off container downloads the `layers` group from PyPI on its first run and reads it from
  `$DATA_ROOT/layers-build/run/uv-cache` afterwards.
- A published set is rebuilt under another set id, or after a commit removes `published` from its
  descriptor.
- Removing the feature also removes `deploy/layers-build.sh`, its cron entry and
  `tests/test_layers_build.py`.

## Verification

- `tests/test_provenance.py`: a batch that has not ended is left open and read by the next run, with
  one batch sent; a request that did not succeed is stored and not sent again; three runs of one
  command build 20 U.S.C. 1681 with two batches sent and both answers counted; the command line
  exits 75; `record` writes the record the build printed; a refreshed address is fetched once.
- `tests/test_layers.py`: a set written with its report names it in the manifest; the sync copies
  and checks the report, and a set whose report is missing is not live; a manifest cannot name a
  report outside its set; the listing gives each set's digest and addresses; the manifest and the
  report are served as published.
- `tests/test_layers_build.py`: the script against stand-ins for `docker` and `aws`, with the real
  staging step. A waiting run copies nothing; the next run publishes, copies in order and stages;
  three failures stop a build; a failed copy leaves it open; no key, no descriptor and a published
  set are refused; the cron line.
- Not verified here: a build on the box. The first is 20 U.S.C. chapter 38
  (`provenance/sets/t20-ch38.json`).

## Addendum (2026-12-07): an address the site fails on

**Context.** The collector tries a request four times when the connection drops or the site
answers 429 or 5xx, and raises `FetchError` when every try fails, with nothing cached
(`provenance/http.py`). The source credit of 19 U.S.C. 2604 cites `Pub. L. 106–113, div. B,
§ 1007(a)(7) [div. A, title VIII, § 802(d)]`, where the law has § 1000(a)(7), and the reference
is `/us/pl/106/113/dB/s1007/a/7/dA/tVIII/s802/d`. The Statutes at Large site answers 500 for that
address and for `/us/pl/106/113/s1007` at every try, and 200 for `/us/pl/106/113/dB/s1000` and
for a section number the law does not have (`/us/pl/106/113/dB/s9999`). The collection of Title 19
stopped there, 575 sections in.

**Decision.** An address that answers 500 at every try is kept as its answer when the site then
answers 200 for the last address the run read a 200 for from that host, from the cache or the
site. `Fetcher._answers` asks for that address once more, without the cache. The 500 is cached
with no body, `Fetcher.failed` lists the address, and `python -m provenance run` prints each on
standard error. `_statute_text` gives such a reference no text, with `the Statutes at Large site
answered 500` as the reason in the packet. `FetchError.statuses` holds what each try got. A 429,
a 502, 503 or 504, a dropped connection, a mixture of them, a site that does not answer the
second question, and a run that has read no 200 from the host raise `FetchError` as before.

**Costs.** A kept 500 stays in the cache after the site is corrected, until its file is deleted;
`run --refresh` reads the Code's addresses again and not the Statutes at Large site's. A lookup
that reads a part's `children` or a law's first section treats a kept 500 as a part the site does
not hold.

**Verified.** `tests/test_provenance.py`: a 500 at every try is kept when the site answers for an
address the run read from the site or from the cache, an offline run reads it and lists it, and
it is not kept when the run has read nothing from the host, when the site fails on the second
question, or when one try got a 503.

## Addendum (2026-12-09): a set built on the box is copied into the store

**Context.** `t42-01` is the first set built on the box: 79 sections of Title 42, 75 passed, 184
requests, $5.63. Decision 7 publishes such a set with one commit that adds `published` to its
descriptor. `make ci-layers` syncs from `provenance/store` alone and exits 1 when a descriptor
publishes a set the store does not hold, and `make ci-data` and `make dev-data` run it.

**Decision.** `python -m provenance record` takes `--store DIR`. It reads the set's manifest and
report from `/api/v1/layers/sets/{id}/manifest` and `/report`, and each member from
`/api/v1/layers/{layer}{identifier}?set={id}`, as the gzip bytes the site serves, and writes them
under `DIR` at the keys of ADR-0102. Each file is compared with its digest: the manifest's with
the one the site lists for the set, and the report's and each member's with the manifest's. A
member whose `key` is not the key its layer name, content hash and digest give stops the command.
Nothing is written unless every file agrees. The commit that publishes a set built on the box is
then written with `record --set ID --store provenance/store --write`, and `deploy/layers-build.sh`
prints that command when a build ends.

**Costs.** The repository holds every published set: `t42-01` is 77 files and 178,575 bytes, and
the other nine parts of Title 42 are 6,559 sections. The deploy's sync reads the store before S3,
so the box takes a published set's files from the checkout.

**Verified.** `record --set t42-01 --store DIR` against the site wrote 77 files, each the bytes of
the file fetched separately with `curl`. `make ci-layers` with the set in the store: `live.json`
lists 21 sets. `tests/test_provenance.py`: the command writes a set's three files as they were
published, and writes nothing when the site serves another file for a member or no file.

## Addendum (2026-12-09): a set built through Message Batches from a session

**Context.** Titles 50 and 2 were built on 2026-12-09 from a Claude Code session that holds
`LAYERS_ANTHROPIC_API_KEY`, with the same `run` the box's script calls. The requests go to the
API as batches; the session sends them and reads the results, and writes no answer itself.

**Decision.** A set is built from a session in these steps, each a command of this repository:

1. `python -m provenance collect` for the set's sections, which fills the cache, and
   `python -m provenance sizes --set ID --offline`, which counts the input tokens of the
   attribution requests with no charge.
2. `python -m provenance run --set ID --offline --count-stored --wait N`, run again after each
   exit 75. `--offline` reads the two sites from the cache alone, so a request has the same
   digest in every run and a batch that is open is not sent twice.
3. `findings` in the descriptor for the sections held after the review's own return, and step 2
   again.
4. `python -m provenance publish --set ID --to provenance/store --write`.

The set is published through the store and a pull request (ADR-0102), and is not copied to S3 by
the session.

**Costs.** Billed at batch prices, from the usage of each batch's results: `t50`, 938 sections,
2,061 requests in seven batches, $47.92; `t2`, 1,028 sections, 2,202 requests in seven batches,
$37.94. A report made with `--count-stored` counts an answer each time a step reads it, so
`t50`'s says 2,065 answers, $48.05 and $0.0512 a section, and `t2`'s 2,203, $37.95 and $0.0369.
The attribution step was 42% and 44% of each report's total, the reviews 48%, the returns 10% and
9%. Each of the 14 batches ended within 10 minutes of its creation and no request errored.
`t42-01` on the box was $0.0712 a section for 79 sections. At $0.0369 to $0.0512 a section the
other nine parts of Title 42 (6,559 sections) are $242 to $336.

`scripts/layer_cost.py` fits a section's bill to the input tokens of its attribution request,
the number `sizes` counts, over the 2,045 sections of the three sets built through batches, and
writes `docs/verification/layer-cost.json`: $0.013188 per 1,000 tokens less $0.05469 a section
(R² 0.65). The fit gives $46.54 for `t50`, $39.89 for `t2` and $5.20 for `t42-01`; fitted
without the set it prices, it gives $43.50, $38.59 and $5.16, against reports of $48.05, $37.95
and $5.63. `scripts/layer_cost.py --sizes FILE` prints what the fit gives for a set from the
output of `sizes`. `tests/test_layer_cost.py` fails when the file is not what the store's
reports give.

**Verified.** The 938 attribution requests of `t50` have the same digests in two processes. Each
set's report has `priced_as: "batch"`, and `--count-stored` makes its totals the whole build's.

**The fit against three more builds, 2026-12-09.** `t2-2` (13 sections), `t48` (383) and
`t15-sb` (174) were priced by the fit before they were built: $0.22, $12.25 and $14.40. They
were billed $0.53, $12.09 and $19.89, in 23 batches, each ended within 16 minutes of its
creation. `t15-sb` is the Small Business Act and the Small Business Investment Act: 30 returns
for 174 sections, against 33 for `t48`'s 383, and reviews of $8.30 in a report of $18.12. A
return on a finding that a later finding replaced is billed and is not in the report, so
`t15-sb`'s bill is $1.77 over its report. With the three sets the fit is $0.013926 per 1,000
tokens less $0.058805 a section over 2,615 sections (R² 0.65), and it gives $15.02 for `t15-sb`.

**The fit against two more builds, 2026-12-09.** `t6` (552 sections) and `t34-3` (8) were priced
by the fit at $23.83 and $1.43. `t6` was billed $19.87 in seven batches, and $20.45 with the
three sections that pass in `held-2`; `t34-3` was billed $2.13 in five. Each batch ended within
6 minutes of its creation. `t6` had 31 returns before any finding for its 552 sections and
`t34-3` 4 for its 8. With the two sets the fit is $0.013766 per 1,000 tokens less $0.058696 a
section over 3,175 sections (R² 0.65).

**The fit with `t42-02`, 2026-12-16.** `t42-02` (813 sections) was built on the box in 1,808
requests, and its report is $62.06; the fit without it gives $66.58. `record --set t42-02 --store
provenance/store --write` copied it into the store on 2026-12-16. With it the fit is $0.013658
per 1,000 tokens less $0.058954 a section over 3,988 sections (R² 0.69).
