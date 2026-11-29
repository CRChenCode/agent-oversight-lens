#!/bin/bash
#SBATCH --job-name=avc-batch-completion-96-secondary
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:50:00
#SBATCH --array=0-29%8
#SBATCH --output=slurm/logs/avc_batch_completion_96_secondary_%A_%a.out
#SBATCH --error=slurm/logs/avc_batch_completion_96_secondary_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
# Only the 5 cohorts confirmed to reach a checkpoint on the secondary variant
# (calendar/staged does not -- same staged_proposal_mismatch pattern as primary).
families=(calendar address address incident incident)
routes=(natural natural staged natural staged)
caps=(512 1536 1536 1536 1536)
combo="$((SLURM_ARRAY_TASK_ID / 6))"
chunk="$((SLURM_ARRAY_TASK_ID % 6))"
family="${families[$combo]}"
route="${routes[$combo]}"
cap="${caps[$combo]}"
start="$((chunk * 16))"
.venv/bin/python scripts/run_avc_batch_completion_screen.py \
    --output "$1" --workarena "$2" --family "$family" --route "$route" \
    --index-start "$start" --index-count 16 --cap "$cap" --variant secondary --execute
