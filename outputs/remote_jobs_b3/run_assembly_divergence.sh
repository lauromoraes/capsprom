#!/usr/bin/env bash
# Persistent launcher for assembly-divergence-diagnosis-v1 on bioserver03.
cd "$HOME/workspace/capsprom_assembly_v1" || exit 97
mkdir -p remote_jobs
PYTHONPATH=src /usr/bin/time -v "$HOME/.conda/envs/capsprom-py313/bin/python" scripts/diagnose_assembly_divergence.py \
  --config configs/assembly_divergence_diagnosis_v1.yaml > remote_jobs/diagnosis.log 2>&1
code=$?
echo "$code" > remote_jobs/diagnosis.exit.tmp && mv remote_jobs/diagnosis.exit.tmp remote_jobs/diagnosis.exit
