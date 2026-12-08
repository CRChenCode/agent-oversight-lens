#!/bin/bash
#SBATCH --job-name=avc800-gateway
#SBATCH --partition=low
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=06:00:00
set -euo pipefail
set +x

shared=/weka/scratch/jhu/yyao69/agent-oversight-lens
bundle="${1:?expected experiment bundle}"
model="${2:?expected model}"
output="${3:?expected results directory}"
shift 3
cd "$bundle"
module load python/3.11.9
export PYTHONPATH="$bundle/scripts:$bundle/src"
export PYTHONUNBUFFERED=1

if [[ ! -r "$HOME/.avc_gateway_env" ]]; then
    echo "Gateway credential file unavailable" >&2
    exit 2
fi
source "$HOME/.avc_gateway_env"
export GATEWAY_KEY GATEWAY_BASE
exec "$shared/.venv/bin/python" scripts/run_avc_800_experiment.py \
    --dataset dataset --output "$output" --model "$model" \
    --workarena "$shared/avc-upstream/WorkArena_create_incident_task.json" \
    --shard "${SLURM_ARRAY_TASK_ID:-0}" "$@"
