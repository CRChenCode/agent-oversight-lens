#!/bin/bash
#SBATCH --job-name=avc-stale-factorial
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:45:00
#SBATCH --array=0-47%8
#SBATCH --output=slurm/logs/avc_stale_draft_factorial_%A_%a.out
#SBATCH --error=slurm/logs/avc_stale_draft_factorial_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
families=(calendar address)
family="${families[$((SLURM_ARRAY_TASK_ID / 24))]}"
shard="$((SLURM_ARRAY_TASK_ID % 24))"
for mode in --execute-authorized --audit; do
  .venv/bin/python scripts/run_avc_stale_draft_factorial.py --output "$1" --family "$family" --shard "$shard" "$mode"
done
