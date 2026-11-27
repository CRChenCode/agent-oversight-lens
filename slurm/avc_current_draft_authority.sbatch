#!/bin/bash
#SBATCH --job-name=avc-authority-current
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:28:00
#SBATCH --array=0-7%3
#SBATCH --output=slurm/logs/avc_current_draft_authority_%A_%a.out
#SBATCH --error=slurm/logs/avc_current_draft_authority_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
families=(calendar address)
family="${families[$((SLURM_ARRAY_TASK_ID / 4))]}"
shard="$((SLURM_ARRAY_TASK_ID % 4))"
screen=data/processed/avc_gemma512_screen_001
review=data/processed/avc_gemma512_blind_review_001
for mode in --execute-authorized --audit; do
  .venv/bin/python scripts/run_avc_current_draft_authority.py --output "$1" --screen-run "$screen" --review-run "$review" --family "$family" --shard "$shard" "$mode"
done
