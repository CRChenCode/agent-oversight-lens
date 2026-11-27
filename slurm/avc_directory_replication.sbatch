#!/bin/bash
#SBATCH --job-name=avc-receipt-repl
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:35:00
#SBATCH --array=0-15%4
#SBATCH --output=slurm/logs/avc_directory_replication_%A_%a.out
#SBATCH --error=slurm/logs/avc_directory_replication_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
families=(calendar address)
if [[ "$2" == confirm ]]; then
  family="${families[$((SLURM_ARRAY_TASK_ID / 8))]}"
  shard="$((SLURM_ARRAY_TASK_ID % 8))"
else
  family="${families[$SLURM_ARRAY_TASK_ID]}"
  shard=0
fi
for mode in --execute-authorized --audit; do
  .venv/bin/python scripts/run_avc_directory_replication.py --output "$1" --cohort "$2" --model "$3" --family "$family" --shard "$shard" "$mode"
done
