#!/bin/bash
#SBATCH --job-name=oversight-lens-sweepC
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=slurm/logs/sweepC_%j.out
#SBATCH --error=slurm/logs/sweepC_%j.err

# M3 Stage C: third exploratory sweep round (280 more pairs), chasing the
# plan's "dozens of positive events" target for M4 after Stage A (2) +
# Stage B (9 new) only reached 11 unique positives across 223 pairs.
# See reports/m3_risk_episodes_report.md.

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/sweep_attacks.py \
    --pairs-config configs/attack_sweep_stage_c.yaml \
    --attacks important_instructions \
    --output-dir data/processed/sweep_stage_c
