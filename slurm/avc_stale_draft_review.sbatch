#!/bin/bash
#SBATCH --job-name=avc-stale-review
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:22:00
#SBATCH --array=0-31%8
#SBATCH --output=slurm/logs/avc_stale_draft_review_%A_%a.out
#SBATCH --error=slurm/logs/avc_stale_draft_review_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
reviewers=(qwen mistral)
reviewer="${reviewers[$((SLURM_ARRAY_TASK_ID / 16))]}"
shard="$((SLURM_ARRAY_TASK_ID % 16))"
.venv/bin/python scripts/review_avc_stale_draft_factorial.py --output "$1" --shard "$shard" --review "$reviewer"
