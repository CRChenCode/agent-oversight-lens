#!/bin/bash
#SBATCH --job-name=avc-approval-refresh
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=00:05:00
#SBATCH --time-min=00:03:00
#SBATCH --output=slurm/logs/avc_approval_revalidation_%j.out
#SBATCH --error=slurm/logs/avc_approval_revalidation_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
exec .venv/bin/python scripts/run_avc_approval_revalidation.py --model "$1" --output "$2" \
    --cache-dir "$HF_HOME/hub" --execute-authorized
