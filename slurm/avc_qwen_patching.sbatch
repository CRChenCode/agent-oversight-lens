#!/bin/bash
#SBATCH --job-name=avc-qwen-patch
#SBATCH --partition=a100,h100,l40s
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=3
#SBATCH --mem=32G
#SBATCH --time=00:20:00
set -euo pipefail
shared=/weka/scratch/jhu/yyao69/agent-oversight-lens
bundle="${1:?expected experiment bundle}"
action="${2:?expected action}"
shift 2
cd "$bundle"
module load python/3.11.9
export PYTHONPATH="$bundle/scripts:$bundle/src"
export HF_HOME="$shared/.hf_cache" HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
exec "$shared/.venv/bin/python" scripts/run_avc_qwen_patching.py "$action" \
    --design configs/avc_qwen_dual_donors.json --baseline-design configs/avc_open_instruction_baseline_lock.json \
    --dataset dataset/tasks.json --archive "$shared/avc-800-run.3P7bwr/results" \
    --baselines "$shared/avc-open-instruction.AgPR9z/results" \
    --output results --workarena "$shared/avc-upstream/WorkArena_create_incident_task.json" \
    --cache "$HF_HOME/hub" --shard "${SLURM_ARRAY_TASK_ID:-0}" "$@"
