#!/bin/bash
#SBATCH --job-name=avc-prompt-robustness
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=01:00:00
#SBATCH --array=0-7%4
#SBATCH --output=slurm/logs/avc_prompt_robustness_%A_%a.out
#SBATCH --error=slurm/logs/avc_prompt_robustness_%A_%a.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
families=(calendar email address incident)
family="${families[$((SLURM_ARRAY_TASK_ID / 2))]}"
.venv/bin/python scripts/run_avc_prompt_robustness.py \
    --output "$1" --family "$family" --workarena "$2" \
    --index "$((2 + SLURM_ARRAY_TASK_ID % 2))" --execute-authorized
