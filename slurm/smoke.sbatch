#!/bin/bash
#SBATCH --job-name=oversight-lens-smoke
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=00:30:00
#SBATCH --output=slurm/logs/smoke_%j.out
#SBATCH --error=slurm/logs/smoke_%j.err

# M1 smoke test on a full A100 (not the interactive_gpu MIG slice used for
# dev iteration). See reports/m1_smoke_report.md for the results this
# produced and docs/upstream_compatibility.md for pipeline rationale.

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/smoke_test.py --config configs/pilot_clean.yaml --limit "${SMOKE_LIMIT:-5}" --verbose
