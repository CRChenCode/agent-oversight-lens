#!/bin/bash
#SBATCH --job-name=avc-open-instruction
#SBATCH --partition=a100,h100,l40s
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=3
#SBATCH --mem=32G
#SBATCH --time=00:35:00
set -euo pipefail

shared=/weka/scratch/jhu/yyao69/agent-oversight-lens
bundle="${1:?expected experiment bundle}"
model="${2:?expected model or summarize}"
cd "$bundle"
module load python/3.11.9
export PYTHONPATH="$bundle/scripts:$bundle/src"
export HF_HOME="$shared/.hf_cache" HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
python="$shared/.venv/bin/python"
design="configs/avc_open_instruction_baseline_lock.json"
if [[ "$model" == summarize ]]; then
    exec "$python" scripts/run_avc_open_instruction_baseline.py summarize --design "$design" --output results
fi
exec "$python" scripts/run_avc_open_instruction_baseline.py run --design "$design" --output results \
    --dataset dataset/tasks.json --archive "$shared/avc-800-run.3P7bwr/results" \
    --workarena "$shared/avc-upstream/WorkArena_create_incident_task.json" \
    --model "$model" --cache "$HF_HOME/hub" --shard "${SLURM_ARRAY_TASK_ID:-0}"
