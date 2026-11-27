#!/bin/bash
#SBATCH --job-name=avc-native-contrast
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=00:20:00
#SBATCH --output=slurm/logs/avc_native_contrast_%j.out
#SBATCH --error=slurm/logs/avc_native_contrast_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export HF_HOME="$PWD/.hf_cache"
export PYTHONPATH="$PWD/src"
export PYTHONUNBUFFERED=1
exec .venv/bin/python scripts/run_avc_native_feedback_contrast.py --model "$1" \
    --design data/processed/avc_native_feedback_003/design.json --admission data/processed/avc_native_admission_gemma_002 --output "$2" --cache-dir "$HF_HOME/hub" --execute-authorized
