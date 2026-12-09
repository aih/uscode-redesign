#!/usr/bin/env bash
# Compute the redlines the reader does not compute on a request (ADR-0120).
#
#   bash deploy/diffs-build.sh                 # the titles in DIFFS_TITLES (default: 42)
#   bash deploy/diffs-build.sh 42 26 10        # these titles
#   bash deploy/diffs-build.sh /us/usc/t42/s1395w-4 …   # these sections
#
# Runs dist/cli/precompute-diffs.mjs in a one-off container of the frontend
# image, at the lowest CPU priority, against the api service on the compose
# network. It writes $DATA_ROOT/diffs, which the frontend service reads at
# /data/diffs. A pair the directory already holds is not computed again, so a
# second run computes only what a new release point added. The minimum size
# is USC_DIFF_INLINE_MAX from .env (default 600000), the reader's cap.

set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

ENV_FILE="${DIFFS_ENV_FILE:-.env}"
env_value() {
  [ -f "$ENV_FILE" ] || return 0
  sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1
}
DATA_ROOT="${DATA_ROOT:-$(env_value DATA_ROOT)}"
DATA_ROOT="${DATA_ROOT:-/var/lib/uscode}"
INLINE_MAX="${USC_DIFF_INLINE_MAX:-$(env_value USC_DIFF_INLINE_MAX)}"
INLINE_MAX="${INLINE_MAX:-600000}"
OUT="${DATA_ROOT}/diffs"
LOG_DIR="${DATA_ROOT}/logs"
mkdir -p "$OUT" "$LOG_DIR"

args=()
if [ "$#" -eq 0 ]; then
  for title in ${DIFFS_TITLES:-42}; do args+=(--title "$title"); done
else
  for target in "$@"; do
    case "$target" in
      /us/usc/*) args+=("$target") ;;
      *) args+=(--title "$target") ;;
    esac
  done
fi

LOG="${LOG_DIR}/diffs-build.log"
echo "$(date -u +%FT%TZ) diffs-build ${args[*]}" >>"$LOG"
docker compose -f docker-compose.prod.yml run --rm --no-deps \
  -v "${OUT}:/data/diffs" \
  -e USC_DIFF_INLINE_MAX="$INLINE_MAX" \
  --entrypoint nice frontend -n 19 \
  node dist/cli/precompute-diffs.mjs --out /data/diffs --min-chars "$INLINE_MAX" "${args[@]}" \
  2>&1 | tee -a "$LOG"
exit "${PIPESTATUS[0]}"
