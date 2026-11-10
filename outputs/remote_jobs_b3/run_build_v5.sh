#!/usr/bin/env bash
# Persistent launcher for grouped build v5 (orig) then reconstructed build v2 (recon) on bioserver03.
cd "$HOME/workspace/capsprom_build_v5" || exit 97
mkdir -p remote_jobs
PY="$HOME/.conda/envs/capsprom-py313/bin/python"
MM="$HOME/tools/mmseqs-b7ef6e0e/bin/mmseqs"
{
  PYTHONPATH=src /usr/bin/time -v "$PY" scripts/build_grouped_domain_window_v4.py --config configs/grouped_domain_window_build_v5.yaml --mmseqs "$MM" --threads 16 &&
  PYTHONPATH=src /usr/bin/time -v "$PY" scripts/build_cnnprom_eukaryotic_reconstructed_v1.py --config configs/cnnprom_eukaryotic_reconstructed_build_v2.yaml --mmseqs "$MM" --threads 16
} > remote_jobs/build.log 2>&1
code=$?
echo "$code" > remote_jobs/build.exit.tmp && mv remote_jobs/build.exit.tmp remote_jobs/build.exit
