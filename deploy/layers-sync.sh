#!/usr/bin/env bash
# The published layer sets, from S3 to the directory the API reads (ADR-0102).
#
#   bash deploy/layers-sync.sh               # every set a descriptor in provenance/sets publishes
#   bash deploy/layers-sync.sh --stage ID    # and a set no descriptor publishes, served to ?set=ID
#
# Runs on the box during a deploy (deploy/deploy-on-box.sh) and by hand to
# stage a set. The work is deploy/layers_sync.py: for each set a descriptor in
# this checkout publishes, it checks every file under $DATA_ROOT/layers against
# the digest that names it, fetches what is missing or differs, and replaces
# live.json with the sets whose files all match. The api container mounts the
# directory read-only at /app/data/layers and looks at live.json every few
# seconds, so a set is served without a restart.
#
# A file is taken from provenance/store in this checkout when it is there, the
# sets whose files are in the repository (ADR-0103), and from the S3 prefix
# otherwise. With no published set, or only sets the repository holds, it
# reads no bucket.
#
# Credentials: the instance role's `s3:GetObject` and `s3:ListBucket` on the
# mirror bucket (deploy/admin-grant.sh, Sid S3Mirror).
#
# LAYERS_SOURCE names another second source, an s3://bucket/prefix or a
# directory.

set -euo pipefail

cd "$(dirname "$0")/.."

MIRROR_BUCKET="${USC_MIRROR_BUCKET:-$(grep -E '^USC_MIRROR_BUCKET=' .env 2>/dev/null | cut -d= -f2- || true)}"
MIRROR_BUCKET="${MIRROR_BUCKET:-uscode-mirror-dreamproit}"
DATA_ROOT="${DATA_ROOT:-$(grep -E '^DATA_ROOT=' .env 2>/dev/null | cut -d= -f2- || true)}"
DATA_ROOT="${DATA_ROOT:-/var/lib/uscode}"

SOURCE="${LAYERS_SOURCE:-s3://${MIRROR_BUCKET}/usc/layers/v1}"
DEST="${DATA_ROOT}/layers"

# Docker creates a missing mount point as root (deploy/publish-demo.sh met the
# same thing), so the directory may exist and not be writable.
if [[ ! -d "$DEST" ]]; then
  mkdir -p "$DEST" 2>/dev/null || sudo mkdir -p "$DEST"
fi
if [[ ! -w "$DEST" ]]; then
  echo "  ${DEST} is not writable by $(id -un); taking ownership"
  sudo chown "$(id -un):$(id -gn)" "$DEST"
fi

exec python3 -I deploy/layers_sync.py --root "$DEST" --from provenance/store --from "$SOURCE" "$@"
