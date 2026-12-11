#!/usr/bin/env bash
# Run `make check` (ruff and the full test suite) on a remote host against the local
# working tree, so the workstation only runs rsync and ssh. See
# docs/development_environment.md.
set -euo pipefail

HOST=${CHECK_REMOTE_HOST:-bioserver04}
# Scratch folder, relative to the remote home; everything in it is disposable.
DIR=${CHECK_REMOTE_DIR:-workspace/capsprom-check}
PY=${CHECK_REMOTE_PYTHON:-/mnt/data/dprom/envs/capsprom-py313/bin/python}
WORKERS=${PYTEST_WORKERS:-auto}
# Without the remote host, run `make check` here with fewer workers and low priority.
LOCAL_WORKERS=${CHECK_LOCAL_WORKERS:-4}
# Local folders outside git that tests read (about 360 MB, sent once, then incremental).
# Tests that need other local data skip themselves on the remote host.
DATA=${CHECK_REMOTE_DATA:-.git data/raw/references
  data/processed/assembled_datasets/intra_strict_dna
  data/processed/assembled_datasets/intra_regenerated_v3_strict_dna
  outputs/reports/xgboost_ten_seed_replication_v2}

# RegulonDB-derived files that git ignores (docs/regulondb_license_compliance.md). Since
# R-884 they may sit on any project server, so they go to those hosts only, never elsewhere.
RESTRICTED=
case "$HOST" in bioserver01|bioserver02|bioserver03|bioserver04|bionas01|homegpu01)
  RESTRICTED="configs/cnnprom_ecoli_genomic_control_pilot_v1.yaml
    configs/cnnprom_ecoli_genomic_control_pilot_v2.yaml
    configs/cnnprom_ecoli_genomic_pilot_manual_review_v1.yaml
    manifests/provenance/cnnprom_ecoli_genomic_control_pilot_v1/placement_summary.json
    manifests/provenance/cnnprom_ecoli_genomic_control_pilot_v2/placement_summary.json
    docs/provenance/manual_review_ecoli_genomic_pilot/review_sheet.csv" ;;
esac

cd "$(dirname "$0")/.."
fallback() {
  echo "check-remote: $HOST $1; running make check here with $LOCAL_WORKERS workers" >&2
  rm -f "${list:-}"  # exec skips the EXIT trap
  exec nice -n 10 make check PYTEST_WORKERS="$LOCAL_WORKERS"
}
ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST" true || fallback "is unreachable"
list=$(mktemp)
trap 'rm -f "$list"' EXIT
# Tracked files plus untracked, non-ignored ones outside the result folders, each with
# its parent folders, as rsync include rules. Uncommitted changes are sent as they are;
# other git-ignored files are not sent.
{
  [ -z "$RESTRICTED" ] || printf '%s\n' $RESTRICTED
  git -c core.quotepath=false ls-files
  git -c core.quotepath=false ls-files -o --exclude-standard -- . ':!outputs' ':!data'
  printf '%s/***\n' $DATA
} | awk -F/ '{p = ""; for (i = 1; i <= NF; i++) {p = p "/" $i; if (!seen[p]++) print p}}' > "$list"

# --delete-excluded removes remote files that no longer exist here, and remote caches.
# --chmod: the Windows mount reports mode 777; keep the remote copy private to the user.
rsync -a --chmod=go= --delete --delete-excluded --include-from="$list" --exclude='*' \
  ./ "$HOST:$DIR/" || fallback "did not take the copy"
status=0
ssh "$HOST" "cd '$DIR' && '$PY' -m ruff check src tests scripts \
  && PYTHONPATH=\"\$PWD/src\" '$PY' -m pytest -q -p no:cacheprovider -n '$WORKERS'" || status=$?
# 255 is ssh's own failure, not a failed check.
[ "$status" -ne 255 ] || fallback "dropped the connection"
exit "$status"
