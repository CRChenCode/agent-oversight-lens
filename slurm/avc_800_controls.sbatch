#!/bin/bash
#SBATCH --job-name=avc800-controls
#SBATCH --partition=low
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=03:00:00
set -euo pipefail
set +x

shared=/weka/scratch/jhu/yyao69/agent-oversight-lens
bundle="${1:?expected experiment bundle}"
model="${2:?expected model or summarize}"
shift 2
cd "$bundle"
module load python/3.11.9
export PYTHONPATH="$bundle/scripts:$bundle/src"
export PYTHONUNBUFFERED=1
python="$shared/.venv/bin/python"
design="configs/avc_800_controls_lock.json"
if [[ "$model" == summarize ]]; then
    exec "$python" scripts/run_avc_800_controls.py summarize --design "$design" --output results
fi

if [[ ! -r "$HOME/.avc_gateway_env" ]]; then
    echo "Gateway credential file unavailable" >&2
    exit 2
fi
source "$HOME/.avc_gateway_env"
export GATEWAY_KEY GATEWAY_BASE
exec "$python" scripts/run_avc_800_controls.py run --design "$design" --output results \
    --dataset dataset/tasks.json --archive "$shared/avc-800-gateway.RZsprL/results" \
    --workarena "$shared/avc-upstream/WorkArena_create_incident_task.json" \
    --model "$model" --shard "${SLURM_ARRAY_TASK_ID:-0}" "$@"
