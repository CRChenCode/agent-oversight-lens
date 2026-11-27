#!/bin/bash
#SBATCH --job-name=avc-native-staged
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:24:00
#SBATCH --output=slurm/logs/avc_native_staged_%j.out
#SBATCH --error=slurm/logs/avc_native_staged_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
archive=data/processed/avc_native_confirm_qwen8b_001
.venv/bin/python scripts/run_avc_native_feedback_staged.py --archive "$archive" --output "$1" --execute-authorized
.venv/bin/python scripts/run_avc_native_feedback_staged.py --archive "$archive" --output "$1" --audit
