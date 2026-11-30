#!/bin/bash
#SBATCH --job-name=avc-original-domains-pilot
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:20:00
#SBATCH --array=0-31%8
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/scripts:$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
families=(calendar email address incident)
family="${families[$((SLURM_ARRAY_TASK_ID / 8))]}"
index="$((SLURM_ARRAY_TASK_ID % 8))"
code_dir="${1:?Specify the frozen pilot code directory}"
output="${2:?Specify the pilot output directory}"
workarena="${3:?Specify the pinned WorkArena snapshot}"
.venv/bin/python "$code_dir/run_avc_heldout_replication_v2.py" \
    --execute-authorized --correction-shown-only --family "$family" --case-index "$index" \
    --workarena "$workarena" --output "$output/$SLURM_ARRAY_TASK_ID"
