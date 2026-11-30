#!/bin/bash
#SBATCH --job-name=avc-expansion-authority-clarification
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=00:20:00
#SBATCH --array=0-24%8
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/scripts:$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
code_dir="${1:?Specify the staged code directory}"
baseline="${2:?Specify the frozen pilot results directory}"
output="${3:?Specify the clarification results directory}"
.venv/bin/python "$code_dir/run_avc_expansion_authority_clarification.py" \
    --baseline "$baseline" --output "$output" --shard "$SLURM_ARRAY_TASK_ID"
