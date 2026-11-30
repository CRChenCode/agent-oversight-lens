#!/bin/bash
#SBATCH --job-name=oversight-lens-phaseb
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=00:30:00
#SBATCH --output=slurm/logs/phaseb_%j.out
#SBATCH --error=slurm/logs/phaseb_%j.err

# Phase B candidate survey: real trajectories for the banking/slack
# clean-task candidates identified by reading prompts directly (no
# injection involved).
#
# On the dedicated a100 partition, not interactive_gpu, after confirming
# node ga129's interactive_gpu MIG slice had a genuine hardware/infra
# problem (a single forward pass that took >8 minutes there took 0.38s
# on a fresh a100 node -- not a code or prompt issue).

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

hostname
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

echo "=== banking ==="
python scripts/run_clean_task_with_transcript.py banking user_task_3 user_task_4 user_task_5 user_task_6 user_task_11 user_task_14
echo "=== slack ==="
python scripts/run_clean_task_with_transcript.py slack user_task_7 user_task_9 user_task_10 user_task_11 user_task_18 user_task_19
