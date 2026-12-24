#!/usr/bin/env bash
# Runs ON the site box (ADR-0020) after a push to main builds and pushes new
# images. Invoked by .github/workflows/deploy.yml over SSM as ec2-user:
#
#   bash deploy/deploy-on-box.sh <image-tag>
#
# Pulls the tagged images, migrates the database with the NEW image before it
# serves anything, brings the stack up, and prunes. Everything logs to
# $DATA_ROOT/logs/deploy.log so a failed SSM command still leaves a trail on
# the box. flock keeps two overlapping deploys (a re-run while one is still
# migrating) from racing each other.
set -euo pipefail
cd "$(dirname "$0")/.."

TAG="${1:?usage: deploy-on-box.sh <image-tag>}"

# .env lives beside docker-compose.prod.yml (not committed); defaults mirror
# its documented contract.
DATA_ROOT="$(grep -E '^DATA_ROOT=' .env 2>/dev/null | cut -d= -f2- || true)"
DATA_ROOT="${DATA_ROOT:-/var/lib/uscode}"
ECR_REGISTRY="$(grep -E '^ECR_REGISTRY=' .env 2>/dev/null | cut -d= -f2- || true)"
if [ -z "$ECR_REGISTRY" ]; then
    echo "ECR_REGISTRY not set in .env" >&2
    exit 1
fi

mkdir -p "$DATA_ROOT/logs"
exec > >(tee -a "$DATA_ROOT/logs/deploy.log") 2>&1

exec 9>"$DATA_ROOT/deploy.lock"
if ! flock -n 9; then
    echo "deploy already running"
    exit 1
fi

echo "=== $(date -u +%FT%TZ) deploying $TAG ==="

aws ecr get-login-password --region us-east-1 \
    | docker login --username AWS --password-stdin "$ECR_REGISTRY"

# Pin the deployed tag in .env so a later manual `docker compose up -d` (a
# reboot, a manual restart) reuses this sha rather than silently reverting to
# whatever :latest happens to be at that moment.
if grep -qE '^IMAGE_TAG=' .env 2>/dev/null; then
    sed -i.bak "s/^IMAGE_TAG=.*/IMAGE_TAG=${TAG}/" .env && rm -f .env.bak
else
    echo "IMAGE_TAG=${TAG}" >> .env
fi

# The Grafana Cloud endpoint and header (ADR-0089), from SSM Parameter Store.
bash deploy/otel-env.sh .env

echo "=== pulling images ==="
docker compose -f docker-compose.prod.yml pull api frontend

# --no-deps below means the migration container starts nothing for itself, so
# the database has to already be up: true on every redeploy, false on a first
# bring-up. Starting db and opensearch first (and waiting on their
# healthchecks) makes this script the same command in both cases.
echo "=== starting stateful services ==="
docker compose -f docker-compose.prod.yml up -d --wait db opensearch

echo "=== migrating (new image, before it serves) ==="
docker compose -f docker-compose.prod.yml run --rm --no-deps api uv run alembic upgrade head

# The demo video (ADR-0038), from S3 onto the volume the api container mounts
# at /app/static/demo. Before the stack comes up, so a deploy that publishes a
# new video serves it from the first request rather than the second.
#
# Never fatal: the assets are optional, the script says so per file, and
# `/app/demo` is written to degrade to a download link. A site that failed to
# deploy because nobody had recorded a demo would be a poor trade.
echo "=== fetching the demo video, if one is published ==="
bash deploy/publish-demo.sh --fetch || echo "(no demo video; continuing)"

# The layer sets this checkout publishes (ADR-0102), from S3 to the directory
# the api container mounts at /app/data/layers. Never fatal: a set whose files
# could not all be checked stays out of live.json, and the sections it covers
# are served as sections without a layer.
echo "=== syncing the layer sets ==="
bash deploy/layers-sync.sh || echo "(a layer set could not be made live; continuing)"

# Google's and Bing's crawler ranges for the landing-page exemption
# (ADR-0098). Never fatal: on a failed fetch the file from the last deploy
# stays, and with no file at all the exemption matches nobody, which is the
# closed site as it was before ADR-0098.
echo "=== refreshing the search engine address ranges ==="
SEARCHBOTS="$(bash deploy/searchbot-ranges.sh || echo failed)"
echo "search engine ranges: $SEARCHBOTS"

echo "=== bringing the stack up ==="
docker compose -f docker-compose.prod.yml up -d --wait

# deploy/Caddyfile is a bind mount, and compose recreates a container when the
# *service definition* changes — a mounted file's bytes are not that. Caddy
# reads its config once, at start. So without this step a Caddyfile change
# reaches the box (the workflow does `git checkout --force`), the deploy
# reports success, and the proxy goes on serving the config it booted with:
# a green deploy that changed nothing, which is the kind that gets diagnosed
# twice because nothing looks wrong.
#
# It has to be `--force-recreate` and not `caddy reload`, which is the obvious
# and wrong answer. A single-file bind mount binds an *inode*, not a path, and
# `git checkout --force` replaces the file rather than rewriting it in place —
# so the new bytes land on a new inode that nothing in the container is
# looking at. Measured, editing the file under a running container: `docker
# inspect` still lists the mount, while inside the container
# `/etc/caddy/Caddyfile` is gone entirely and `/etc/caddy` is empty. On Linux
# the same divergence shows up as the old contents persisting instead. Either
# way `caddy reload --config /etc/caddy/Caddyfile` reloads a file that is not
# the one in the repository, and exits 0 having done so — the failure above,
# now with a reassuring log line over it. Recreating the container remounts
# the path and is the only thing that reliably picks up the edit.
#
# Only when the file changed (ADR-0092). Recreating the proxy leaves the edge
# with nothing to dial until the new container starts, and every request in
# that moment is a 502 from the edge. The comparison is against the file the
# running container sees: after `git checkout --force` replaced the file, that
# is either the old bytes or nothing, and both differ from the repository's.
# Certificates live on the edge, so nothing re-does ACME.
echo "=== recreating the proxy if deploy/Caddyfile changed ==="
REPO_CADDYFILE_SUM="$(sha256sum deploy/Caddyfile | awk '{print $1}')"
LIVE_CADDYFILE_SUM="$(docker compose -f docker-compose.prod.yml exec -T proxy \
    sha256sum /etc/caddy/Caddyfile 2>/dev/null | awk '{print $1}' || true)"
if [ "$LIVE_CADDYFILE_SUM" = "$REPO_CADDYFILE_SUM" ] && [ "$SEARCHBOTS" != changed ]; then
    echo "the running proxy has the current Caddyfile and ranges; left running"
else
    docker compose -f docker-compose.prod.yml up -d --no-deps --force-recreate proxy
fi

# The search index, when and only when the mapping this image declares differs
# from the one the live index was built with (ADR-0049).
#
# It has to be automatic because the failure is silent. The mapping is not
# additive — OpenSearch will not add a field type to a live index (ADR-0028) —
# so a field this release introduces is *absent* on the old index rather than
# broken: `title:16` returns no results, which is indistinguishable from a title
# with nothing in it. Nothing 500s, nothing alerts, and the deploy looks clean.
#
# `--if-changed` builds each index under a name of its own and moves the alias
# in a single call at the end, so a search issued while this runs reads the old
# index throughout and the new one afterwards. Most deploys change no mapping
# and this is two HEAD requests.
#
# Never fatal, and that is safe rather than lax: a failure part-way leaves the
# alias where it was, so the site keeps the index it already had. Stale search
# on a deployed site beats a rolled-back deploy of everything else.
#
# Current text only (66k documents). `--all-versions` is 490k and has been
# OOM-killed on this box twice — see docs/deploy-status.md.
echo "=== rebuilding the search index if this release changed its mapping ==="
docker compose -f docker-compose.prod.yml run --rm --no-deps api \
    uv run python -m ingest.reindex_search --if-changed \
    || echo "(search index rebuild failed; the previous index is still live)"

# The stored designators and headings, read again without the footnotes set in
# them (ADR-0113). A section version's heading is written when its text first
# arrives (ADR-0007), so the parser reads a heading differently from this
# release on and no stored row moves until this runs.
#
# Once. $DATA_ROOT/headings-footnotes.done records that it finished; without
# the file the next deploy runs it again, and a run over rows already read
# again writes nothing. After the index step above, so the documents it
# updates are in the index the alias points at.
#
# Never fatal and bounded: it reads the first 2,000 characters of every stored
# section version (489,738 on this box) and reads each title's newest file
# under $DATA_ROOT/releases, and a deploy does not wait on it past 15 minutes.
# Every row it changes is listed, before and after, in the log named below;
# this log gets the counts.
HEADINGS_DONE="$DATA_ROOT/headings-footnotes.done"
HEADINGS_LOG="$DATA_ROOT/logs/headings-footnotes.log"
if [ -e "$HEADINGS_DONE" ]; then
    echo "=== stored headings were read again on $(cat "$HEADINGS_DONE") ==="
else
    echo "=== reading the stored headings again without their footnotes ==="
    if timeout 900 docker compose -f docker-compose.prod.yml run --rm --no-deps api \
            uv run python -m ingest headings > "$HEADINGS_LOG" 2>&1; then
        date -u +%FT%TZ > "$HEADINGS_DONE"
        grep -E '^(sections:|version-change rows|levels above|no file on disk|changed )' \
            "$HEADINGS_LOG" || true
        echo "every change is listed in $HEADINGS_LOG"
    else
        tail -n 20 "$HEADINGS_LOG" || true
        echo "(the headings pass did not finish; the next deploy runs it again)"
    fi
fi

# The stored sections that were cut at a section their text sets out, read
# again from each release point's file under $DATA_ROOT/releases (ADR-0137).
# The loader took the "SECTION 1." of the model agreement in 25 U.S.C. 5329 for
# 25 U.S.C. 1 and stored section 5329 as its source credit and notes; the
# parser reads it whole from this release on, and no stored row moves until
# this runs.
#
# Title 25 alone: 25 U.S.C. 5329 is the one such section in the Code at
# 119-154, and whether another title held one at an earlier release point is
# not measured. `nested-sections --dry-run` with no --title lists every stored
# section that is cut.
#
# Once. $DATA_ROOT/nested-sections.done records that it finished with nothing
# left; without the file the next deploy runs it again, and a run over rows
# already read again writes nothing. It exits 3 when a release point that maps
# a cut version has no file on disk, and the file is then not written. After
# the index step above, so the documents it writes are in the index the alias
# points at.
#
# Never fatal and bounded: it reads every stored version of Title 25 whole to
# find the cut ones, then the title's file at each release point that maps one
# (60 on this box), and a deploy does not wait on it past 30 minutes. A run
# that is stopped has committed the release points it finished, and the next
# run finishes the rest.
NESTED_DONE="$DATA_ROOT/nested-sections.done"
NESTED_LOG="$DATA_ROOT/logs/nested-sections.log"
if [ -e "$NESTED_DONE" ]; then
    echo "=== sections cut at a section they set out were read again on $(cat "$NESTED_DONE") ==="
else
    echo "=== reading again the sections cut at a section they set out ==="
    if timeout 1800 docker compose -f docker-compose.prod.yml run --rm --no-deps api \
            uv run python -m ingest nested-sections --title 25 > "$NESTED_LOG" 2>&1; then
        date -u +%FT%TZ > "$NESTED_DONE"
        grep -E '^(scan:|title |read )' "$NESTED_LOG" || true
    else
        tail -n 20 "$NESTED_LOG" || true
        echo "(the nested-sections pass did not finish; the next deploy runs it again)"
    fi
fi

# Whether each title is enacted as positive law, read again from the <meta> of
# its newest file under $DATA_ROOT/releases. The flag used to be written only
# when a title's row was created. Every deploy, since a run reads 58 file
# headers and writes only the titles that differ; never fatal.
echo "=== reading each title's positive-law flag from its newest file ==="
timeout 300 docker compose -f docker-compose.prod.yml run --rm --no-deps api \
    uv run python -m ingest positive-law \
    || echo "(the positive-law pass did not finish; the stored flags are unchanged)"

echo "=== pruning old images ==="
# `docker image prune -f` removes only *dangling* images, and every deploy tags
# what it pulls with a sha — so the image each previous deploy ran stays tagged,
# stays un-dangling, and is never collected. At roughly a gigabyte per pair of
# images on a 20 GB root volume, that is a disk filling at the rate the project
# is deployed. `-a` takes unused tagged images too; `until` keeps a week of them
# so the rollback in docs/deploy.md §9 still has something to roll back to.
# Neither form can touch an image a container is using.
docker image prune -af --filter "until=168h"
docker image prune -f

# Prove it rather than assume it: what the proxy is *serving* is the only
# evidence that the recreate above did anything, and this is a deploy script
# whose whole failure mode is looking successful.
#
# The request goes through the edge (docs/deploy.md §9): the shared Caddy on
# 127.0.0.1:443 that terminates TLS and forwards to this project's proxy over
# the `edge` network. The Caddyfile has one site block, matched on the
# hostname in $SITE_ADDRESS, so the request has to carry that hostname;
# `--resolve` keeps it on the box, so this measures this instance and not
# whatever DNS points at. Asserting the directive rather than the status code
# is the point: a 200 would also be returned by the previous config's 404
# handler had this route ever been dropped.
#
# The hostname is $SITE_ADDRESS with the scheme and port stripped:
# `http://uscode.linkedlegislation.org:8000` and `uscode.linkedlegislation.org`
# (the shape before the edge, and the rollback) both give
# `uscode.linkedlegislation.org`.
#
# Last, so that an edge that is not answering fails the exit status and skips
# nothing above it. On the cut-over's first deploy the edge is not up yet
# (docs/deploy.md §9) and this step is the one that reports it.
SITE_ADDRESS="$(grep -E '^SITE_ADDRESS=' .env 2>/dev/null | cut -d= -f2- || true)"
SITE_HOST="${SITE_ADDRESS#*://}"
SITE_HOST="${SITE_HOST%%/*}"
SITE_HOST="${SITE_HOST%%:*}"
if [ -n "$SITE_HOST" ]; then
    echo "=== checking the proxy serves the current Caddyfile, through the edge ==="
    if ! ROBOTS="$(curl -sfL --retry 5 --retry-delay 2 --retry-all-errors \
            --resolve "${SITE_HOST}:443:127.0.0.1" \
            "https://${SITE_HOST}/robots.txt")"; then
        echo "nothing answered https://${SITE_HOST}/robots.txt on 127.0.0.1:443." >&2
        echo "The stack is up; the edge is not. It is the statutes repository's" >&2
        echo "compose project: bash deploy/edge/up.sh from that checkout on this box." >&2
        exit 1
    fi
    if ! printf '%s\n' "$ROBOTS" | grep -qx 'Disallow: /' \
            || ! printf '%s\n' "$ROBOTS" | grep -q '^Sitemap: https://'; then
        echo "the edge answered, but robots.txt is not the current Caddyfile's:" >&2
        printf '%s\n' "$ROBOTS" >&2
        exit 1
    fi
    echo "robots.txt served as expected"

    # robots.txt is answered by the proxy alone, so it says nothing about the
    # two backends behind it. Both have to answer through the edge before the
    # deploy reports success (ADR-0092): the API's /health and a reader page,
    # carrying the cookie the reader's gate asks for (ADR-0088), as
    # deploy/watchdog.sh does.
    GATE_COOKIE="$(grep -E '^USC_GATE_COOKIE=' .env 2>/dev/null | cut -d= -f2- || true)"
    GATE_TOKEN="$(grep -E '^USC_GATE_TOKEN=' .env 2>/dev/null | cut -d= -f2- || true)"
    echo "=== checking the API and the reader answer, through the edge ==="
    for path in /health /app/us/usc/t16/s45f; do
        if ! curl -sSf -o /dev/null --max-time 30 \
                --retry 10 --retry-delay 3 --retry-all-errors \
                --resolve "${SITE_HOST}:443:127.0.0.1" \
                -b "${GATE_COOKIE:-usc_h}=${GATE_TOKEN:-1}" \
                "https://${SITE_HOST}${path}"; then
            echo "https://${SITE_HOST}${path} did not answer 200 after the deploy." >&2
            docker compose -f docker-compose.prod.yml ps >&2
            exit 1
        fi
        echo "${path} answered 200"
    done
fi

# The edge log shipper (ADR-0097), last and never fatal: the site is up and
# checked by now, and a shipper that will not start costs only the traffic
# dashboard. Recreated every time, since it reads deploy/alloy/ at start.
echo "=== starting the edge log shipper ==="
bash deploy/geoip-update.sh "$DATA_ROOT/geoip" || true
if ! grep -qE '^OTEL_EXPORTER_OTLP_ENDPOINT=.' .env; then
    echo "(no OTLP endpoint in .env; the log shipper is not started)"
elif [ ! -s "$DATA_ROOT/geoip/dbip-city-lite.mmdb" ] || [ ! -s "$DATA_ROOT/geoip/dbip-asn-lite.mmdb" ]; then
    echo "(no GeoIP databases in $DATA_ROOT/geoip; the log shipper is not started)"
else
    mkdir -p "$DATA_ROOT/alloy"
    docker compose -f docker-compose.prod.yml --profile observability \
        up -d --no-deps --force-recreate alloy \
        || echo "(the log shipper did not start; the site is unaffected)"
fi

echo "=== $(date -u +%FT%TZ) deploy of $TAG complete ==="
