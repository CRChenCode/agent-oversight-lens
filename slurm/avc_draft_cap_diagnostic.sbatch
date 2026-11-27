#!/bin/bash
#SBATCH --job-name=avc-draft-cap
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:35:00
#SBATCH --output=slurm/logs/avc_draft_cap_diagnostic_%j.out
#SBATCH --error=slurm/logs/avc_draft_cap_diagnostic_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
source=data/processed/avc_authorization_fact_matrix_003
.venv/bin/python scripts/run_avc_draft_cap_diagnostic.py --source "$source" --output "$1" --model "$2" --execute-authorized
.venv/bin/python scripts/run_avc_draft_cap_diagnostic.py --source "$source" --output "$1" --model "$2" --audit
