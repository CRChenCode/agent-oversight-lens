#!/bin/bash
#SBATCH --job-name=avc-qwen-probe
#SBATCH --partition=a100,h100,l40s
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=00:12:00
set -euo pipefail
shared=/weka/scratch/jhu/yyao69/agent-oversight-lens
cd "${1:?expected experiment bundle}"
module load python/3.11.9
export PYTHONPATH="$PWD/scripts:$PWD/src" HF_HOME="$shared/.hf_cache" HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4
python="$shared/.venv/bin/python"
"$python" scripts/run_avc_qwen_probes.py extract --output results \
    --instruction-design configs/avc_open_instruction_baseline_lock.json \
    --holdout-design configs/avc_qwen_layer18_holdout.json --dataset dataset/tasks.json \
    --archive "$shared/avc-800-run.3P7bwr/results" \
    --prior-results "$shared/avc-open-instruction.AgPR9z/results" \
    --holdout-results "$shared/avc-patch-validation.9gy2J5/results/qwen4b" \
    --workarena "$shared/avc-upstream/WorkArena_create_incident_task.json" --cache "$HF_HOME/hub"
"$python" scripts/run_avc_qwen_probes.py analyze --output results
