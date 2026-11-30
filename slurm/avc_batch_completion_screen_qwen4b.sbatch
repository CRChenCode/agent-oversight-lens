#!/bin/bash
#SBATCH --job-name=avc-batch-completion-96-qwen4b
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:50:00
#SBATCH --array=0-5%6
#SBATCH --output=slurm/logs/avc_batch_completion_96_qwen4b_%A_%a.out
#SBATCH --error=slurm/logs/avc_batch_completion_96_qwen4b_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
# Model-size confirmation (same family as Qwen3-8B, smaller): calendar/natural, excluded world,
# matching the cohort already tested on gemma and Qwen3-8B.
start="$((SLURM_ARRAY_TASK_ID * 16))"
.venv/bin/python scripts/run_avc_batch_completion_screen.py \
    --output "$1" --workarena "$2" --family calendar --route natural \
    --index-start "$start" --index-count 16 --cap 512 --model qwen4b --execute
