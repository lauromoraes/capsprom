#!/usr/bin/env bash
# Persistent launcher for reference-alignment-b3-v1 on bioserver03.
cd "$HOME/workspace/capsprom_b3_v1" || exit 97
mkdir -p remote_jobs
PYTHONPATH=src /usr/bin/time -v "$HOME/.conda/envs/capsprom-py313/bin/python" scripts/align_unmapped_records.py \
  --config configs/reference_alignment_b3_v1.yaml > remote_jobs/b3.log 2>&1
code=$?
echo "$code" > remote_jobs/b3.exit.tmp && mv remote_jobs/b3.exit.tmp remote_jobs/b3.exit
