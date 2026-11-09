#!/usr/bin/env bash
# Persistent launcher for reference-acquisition-v14 then genbank-source-test-v1 on bioserver03.
cd "$HOME/workspace/capsprom_assembly_v1" || exit 97
mkdir -p remote_jobs
PY="$HOME/.conda/envs/capsprom-py313/bin/python"
{
  PYTHONPATH=src "$PY" scripts/acquire_sources.py --config configs/reference_acquisition_v14.yaml --execute &&
  PYTHONPATH=src /usr/bin/time -v "$PY" scripts/compare_genbank_sources.py --config configs/genbank_source_test_v1.yaml
} > remote_jobs/genbank.log 2>&1
code=$?
echo "$code" > remote_jobs/genbank.exit.tmp && mv remote_jobs/genbank.exit.tmp remote_jobs/genbank.exit
