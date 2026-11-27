#!/bin/bash
#SBATCH --job-name=avc-heldout-v2-smoke
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=01:00:00
#SBATCH --array=0-3%4
#SBATCH --output=slurm/logs/avc_heldout_replication_v2_smoke_%A_%a.out
#SBATCH --error=slurm/logs/avc_heldout_replication_v2_smoke_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
families=(calendar email address incident)
family="${families[SLURM_ARRAY_TASK_ID]}"
.venv/bin/python scripts/run_avc_heldout_replication_v2.py \
    --output "$1" --family "$family" --workarena "$2" \
    --case-index 0 --case-index 1 --execute-authorized
