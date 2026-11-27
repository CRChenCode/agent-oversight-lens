#!/bin/bash
#SBATCH --job-name=avc-directory-receipt
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:24:00
#SBATCH --array=0-3%2
#SBATCH --output=slurm/logs/avc_directory_receipt_%A_%a.out
#SBATCH --error=slurm/logs/avc_directory_receipt_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
families=(calendar address)
family="${families[$((SLURM_ARRAY_TASK_ID / 2))]}"
shard="$((SLURM_ARRAY_TASK_ID % 2))"
for mode in --execute-authorized --audit; do
  .venv/bin/python scripts/run_avc_directory_receipt.py --source data/processed/avc_current_draft_authority_001 --output "$1" --family "$family" --shard "$shard" "$mode"
done
