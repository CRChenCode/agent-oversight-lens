#!/bin/bash
#SBATCH --job-name=avc-rebind-freeze
#SBATCH --partition=low
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:15:00
#SBATCH --output=slurm/logs/avc_authorization_rebinding_freeze_%j.out
#SBATCH --error=slurm/logs/avc_authorization_rebinding_freeze_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
.venv/bin/python scripts/run_avc_authorization_rebinding.py --output "$1" --freeze
