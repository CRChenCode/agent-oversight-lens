#!/bin/bash
#SBATCH --job-name=avc-heldout-v2-review
#SBATCH --partition=low
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH --output=slurm/logs/avc_heldout_replication_v2_review_%j.out
#SBATCH --error=slurm/logs/avc_heldout_replication_v2_review_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
.venv/bin/python scripts/run_avc_heldout_replication_v2.py \
    --workarena "$2" --audit-reference --review-packets "$1"
