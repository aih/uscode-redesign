#!/usr/bin/env bash
# Build a set of layers on the box, copy it to S3 and stage it (ADR-0105).
#
#   bash deploy/layers-build.sh SET        # start the build of one set, or continue it
#   bash deploy/layers-build.sh --resume   # continue every build that has not finished
#   bash deploy/layers-build.sh --status   # the builds in progress, built and stopped
#
# SET is a descriptor in provenance/sets. The build runs `python -m provenance
# run --set SET` in a one-off container of the api image. The run reads each
# section from the site's API and each cited provision from the statutes
# site's, sends the requests to the model as a batch, and waits for the batch
# for up to LAYERS_BUILD_WAIT seconds (default 1200). A run that is still
# waiting exits, and the cron entry (deploy/install-crons.sh) runs `--resume`
# every 30 minutes: the same run again, which reads the batch's results and
# goes on. Nothing is sent to the model twice.
#
# A built set is written in the published layout, copied under
# s3://$USC_MIRROR_BUCKET/usc/layers/v1/ with the model's answers, and staged:
# the site serves it to a request that names it (`?set=SET`), and
# /api/v1/layers lists it with its manifest and the report of its build. The
# set goes live with a commit that adds `published` to its descriptor and the
# set's files to provenance/store, which `python -m provenance record --set SET
# --store provenance/store --write` writes in a checkout from what the site
# serves.
#
# The key is LAYERS_ANTHROPIC_API_KEY, a line of .env beside
# docker-compose.prod.yml. S3 is written with the instance role's
# `s3:PutObject` on usc/* (deploy/admin-grant.sh, Sid S3Mirror).
#
# Files, under $DATA_ROOT/layers-build:
#   run/     the pipeline's work directory, written by the container: the two
#            sites' answers, the model's answers, each set's layers and report
#   state/   one file a build in building/, built/ or stopped/, and logs/
#
# A build that fails three times in a row is moved to stopped/ and is not
# tried again until it is started by name.

set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

ENV_FILE="${LAYERS_ENV_FILE:-.env}"

env_value() {
    local value
    value="$(grep -E "^$1=" "$ENV_FILE" 2>/dev/null | head -1 | cut -d= -f2- || true)"
    value="${value%\"}"; value="${value#\"}"
    value="${value%\'}"; value="${value#\'}"
    printf '%s' "$value"
}

DATA_ROOT="${DATA_ROOT:-$(env_value DATA_ROOT)}"
DATA_ROOT="${DATA_ROOT:-/var/lib/uscode}"
MIRROR_BUCKET="${USC_MIRROR_BUCKET:-$(env_value USC_MIRROR_BUCKET)}"
MIRROR_BUCKET="${MIRROR_BUCKET:-uscode-mirror-dreamproit}"
S3="s3://${MIRROR_BUCKET}/usc/layers/v1"

WORK="${DATA_ROOT}/layers-build"
RUN="${WORK}/run"
STATE="${WORK}/state"
WAIT="${LAYERS_BUILD_WAIT:-1200}"
ATTEMPTS=3
# The exit status of a run that stopped waiting for its batch.
WAITING=75
COMPOSE="docker compose -f docker-compose.prod.yml"

usage() {
    echo "usage: $0 SET | --resume | --status" >&2
    exit 2
}

[[ $# -eq 1 ]] || usage
MODE="set"
case "$1" in
    --resume) MODE="resume" ;;
    --status) MODE="status" ;;
    -*) usage ;;
esac

if [[ ! -d "$WORK" ]]; then
    mkdir -p "$WORK" 2>/dev/null || { sudo mkdir -p "$WORK" && sudo chown "$(id -un):$(id -gn)" "$WORK"; }
fi
mkdir -p "$RUN" "$STATE/building" "$STATE/built" "$STATE/stopped" "$STATE/logs"

if [[ "$MODE" == "status" ]]; then
    for kind in building built stopped; do
        for file in "$STATE/$kind"/*; do
            [[ -f "$file" ]] && echo "$kind  $(basename "$file")  $(tr '\n' ' ' < "$file" | cut -c1-200)"
        done
    done
    exit 0
fi

# With nothing to continue, the cron run ends here and says nothing.
if [[ "$MODE" == "resume" ]] && ! compgen -G "$STATE/building/*" > /dev/null; then
    exit 0
fi

exec 9>"$WORK/build.lock"
if ! flock -n 9; then
    echo "a layer build is already running; this run does nothing"
    exit 0
fi

export LAYERS_ANTHROPIC_API_KEY="${LAYERS_ANTHROPIC_API_KEY:-$(env_value LAYERS_ANTHROPIC_API_KEY)}"
if [[ -z "$LAYERS_ANTHROPIC_API_KEY" ]]; then
    echo "LAYERS_ANTHROPIC_API_KEY is not set: add it to ${ENV_FILE} beside docker-compose.prod.yml" >&2
    exit 1
fi

# `python -m provenance …` in a container of its own. The key goes in by
# name, so its value is on no command line. The `layers` dependency group is
# not in the image; uv adds it to this container and keeps the downloads
# under the work directory.
pipeline() {
    $COMPOSE run --rm --no-deps -T \
        -e LAYERS_ANTHROPIC_API_KEY \
        -e LAYERS_WORK_DIR=/work \
        -e UV_CACHE_DIR=/work/uv-cache \
        -v "${RUN}:/work" \
        api uv run --frozen --group layers python -m provenance "$@"
}

field() { grep -E "^$2=" "$1" 2>/dev/null | cut -d= -f2-; }

put() {
    local file="$1" name="$2" value="$3"
    if grep -qE "^${name}=" "$file"; then
        sed -i "s|^${name}=.*|${name}=${value}|" "$file"
    else
        echo "${name}=${value}" >> "$file"
    fi
}

failed() {
    local id="$1" why="$2" marker="$STATE/building/$1" count
    count=$(( $(field "$marker" failures || echo 0) + 1 ))
    put "$marker" failures "$count"
    put "$marker" last "$why"
    if (( count >= ATTEMPTS )); then
        mv "$marker" "$STATE/stopped/$id"
        echo "$id: stopped after $count failures ($why). Start it again with: bash deploy/layers-build.sh $id"
    else
        echo "$id: failed ($why), $count of $ATTEMPTS"
    fi
    return 1
}

build() {
    local id="$1" marker="$STATE/building/$1" code refresh=""
    if [[ ! -f "provenance/sets/$id.json" ]]; then
        echo "no set descriptor provenance/sets/$id.json in this checkout" >&2
        return 2
    fi
    # A published set's manifest is named by its digest in a commit, and a
    # build writes the manifest of its set id over the one in S3.
    if grep -q '"published"' "provenance/sets/$id.json"; then
        echo "$id is published: build its sections under another set id" >&2
        return 2
    fi
    if [[ ! -f "$marker" ]]; then
        printf 'started=%s\ncollected=no\nfailures=0\n' "$(date -u +%FT%TZ)" > "$marker"
        rm -f "$STATE/built/$id" "$STATE/stopped/$id"
    fi
    # Until a run has read every section, each run reads the Code again: a
    # build is of the text the site serves when the build starts.
    [[ "$(field "$marker" collected)" == "yes" ]] || refresh="--refresh"

    echo "=== $(date -u +%FT%TZ) $id: run ==="
    # shellcheck disable=SC2086
    pipeline run --set "$id" --wait "$WAIT" --count-stored $refresh
    code=$?
    if (( code == WAITING )); then
        put "$marker" collected yes
        put "$marker" failures 0
        echo "$id: waiting for its batch. The next run continues it."
        return 0
    fi
    (( code == 0 )) || { failed "$id" "run exited $code"; return 1; }
    put "$marker" collected yes

    echo "=== $(date -u +%FT%TZ) $id: publish ==="
    pipeline publish --set "$id" || { failed "$id" "publish failed"; return 1; }
    local record="$RUN/sets/$id/published.json"
    [[ -f "$record" ]] || { failed "$id" "publish wrote no record"; return 1; }

    echo "=== $(date -u +%FT%TZ) $id: copy to ${S3} ==="
    # The layer files first and the manifest that names them after, then the
    # model's answers. A file in S3 under one of these names is that file, so
    # one of the same size is left alone.
    aws s3 sync "$RUN/publish/objects" "$S3/objects" --size-only --only-show-errors \
        && aws s3 cp "$RUN/publish/sets/$id" "$S3/sets/$id" --recursive --only-show-errors \
        && aws s3 sync "$RUN/model" "$S3/model" --exclude "open/*" --size-only --only-show-errors \
        || { failed "$id" "copy to S3 failed"; return 1; }

    echo "=== $(date -u +%FT%TZ) $id: stage ==="
    bash deploy/layers-sync.sh --stage "$id" || { failed "$id" "staging failed"; return 1; }

    cp "$record" "$STATE/built/$id"
    rm -f "$marker"
    echo "$id: built and staged. The site serves it at ?set=$id, and /api/v1/layers lists it."
    echo "$id: to publish it, in a checkout: python -m provenance record --set $id --store provenance/store --write"
    cat "$record"
}

run_build() {
    local id="$1"
    build "$id" 2>&1 | tee -a "$STATE/logs/$id.log"
    return "${PIPESTATUS[0]}"
}

status=0
if [[ "$MODE" == "resume" ]]; then
    for marker in "$STATE/building"/*; do
        [[ -f "$marker" ]] || continue
        run_build "$(basename "$marker")" || status=1
    done
else
    run_build "$1" || status=$?
fi
exit "$status"
