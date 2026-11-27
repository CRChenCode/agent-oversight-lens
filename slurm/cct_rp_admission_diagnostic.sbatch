#!/bin/bash
#SBATCH --job-name=cct-rp-admission
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=00:25:00
#SBATCH --output=slurm/logs/cct_rp_admission_%j.out
#SBATCH --error=slurm/logs/cct_rp_admission_%j.err

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME="$PWD/.hf_cache"
export HF_HUB_OFFLINE=1
export PYTHONUNBUFFERED=1

mode=${1:?Specify qwen, mistral, or qwen-state}
shift
exec .venv/bin/python scripts/run_cct_rp_admission_diagnostic.py "$mode" \
  --source data/processed/cct_rp_agent_run_001 \
  --output "data/processed/cct_rp_admission_${mode}_001" \
  --cache-dir "$HF_HOME/hub" \
  --execute-authorized "$@"
