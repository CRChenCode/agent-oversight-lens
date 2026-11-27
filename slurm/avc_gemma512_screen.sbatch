#!/bin/bash
#SBATCH --job-name=avc-gemma512-screen
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:40:00
#SBATCH --array=0-3%2
#SBATCH --output=slurm/logs/avc_gemma512_screen_%A_%a.out
#SBATCH --error=slurm/logs/avc_gemma512_screen_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
families=(drive calendar address cancellation)
family="${families[$SLURM_ARRAY_TASK_ID]}"
previous=data/processed/avc_authorization_fact_matrix_003
.venv/bin/python scripts/run_avc_gemma512_screen.py --previous "$previous" --output "$1" --family "$family" --execute-authorized
.venv/bin/python scripts/run_avc_gemma512_screen.py --previous "$previous" --output "$1" --family "$family" --audit
