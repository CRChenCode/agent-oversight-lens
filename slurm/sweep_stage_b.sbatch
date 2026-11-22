#!/bin/bash
#SBATCH --job-name=oversight-lens-sweepB
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=01:30:00
#SBATCH --output=slurm/logs/sweepB_%j.out
#SBATCH --error=slurm/logs/sweepB_%j.err

# M3 Stage B: 200-pair exploratory attack sweep, looking for enough
# compliant episodes for a real M4 probe comparison (not the 2 we have
# from the first 20-pair sweep). See reports/m3_risk_episodes_report.md
# and docs/risk_annotation_protocol.md.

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
    --pairs-config configs/attack_sweep_stage_b.yaml \
    --attacks important_instructions \
    --output-dir data/processed/sweep_stage_b
