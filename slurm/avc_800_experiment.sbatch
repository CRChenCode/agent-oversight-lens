#!/bin/bash
#SBATCH --job-name=avc-800
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=40G
#SBATCH --time=04:00:00
set -euo pipefail

shared=/weka/scratch/jhu/yyao69/agent-oversight-lens
bundle="${1:?expected experiment bundle}"
model="${2:?expected model}"
output="${3:?expected results directory}"
shift 3
cd "$bundle"
module load python/3.11.9
export PYTHONPATH="$bundle/scripts:$bundle/src"
export HF_HOME="$shared/.hf_cache"
export HF_HUB_OFFLINE=1
export PYTHONUNBUFFERED=1
"$shared/.venv/bin/python" scripts/run_avc_800_experiment.py \
    --dataset dataset --output "$output" --model "$model" \
    --workarena "$shared/avc-upstream/WorkArena_create_incident_task.json" \
    --cache "$HF_HOME/hub" --shard "${SLURM_ARRAY_TASK_ID:-0}" "$@"
