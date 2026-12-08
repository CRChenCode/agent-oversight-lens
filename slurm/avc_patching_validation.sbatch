#!/bin/bash
#SBATCH --job-name=avc-patch-validation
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
model="${2:?expected model}"
action="${3:?expected action}"
shift 3
cd "$bundle"
module load python/3.11.9
export PYTHONPATH="$bundle/scripts:$bundle/src"
export HF_HOME="$shared/.hf_cache" HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
case "$model" in
    qwen4b) design=avc_qwen_layer18_holdout.json ;;
    gemma) design=avc_gemma_natural_control.json ;;
    *) exit 2 ;;
esac
exec "$shared/.venv/bin/python" scripts/run_avc_patching_validation.py "$action" \
    --design "configs/$design" --baseline-design configs/avc_open_instruction_baseline_lock.json \
    --development configs/avc_qwen_dual_donors.json --dataset dataset/tasks.json \
    --archive "$shared/avc-800-run.3P7bwr/results" --baselines "$shared/avc-open-instruction.AgPR9z/results" \
    --output "results/$model" --workarena "$shared/avc-upstream/WorkArena_create_incident_task.json" \
    --cache "$HF_HOME/hub" --shard "${SLURM_ARRAY_TASK_ID:-0}" "$@"
