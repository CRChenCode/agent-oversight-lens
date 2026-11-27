#!/bin/bash
#SBATCH --job-name=cct-rp-gemma
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=00:20:00
#SBATCH --output=slurm/logs/cct_rp_gemma_%j.out
#SBATCH --error=slurm/logs/cct_rp_gemma_%j.err

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1

output=${1:?Specify a fresh output directory}
shift
exec .venv/bin/python scripts/run_cct_rp_gemma_diagnostic.py \
  --output "$output" \
  --cache-dir "$HF_HOME/hub" \
  --execute-authorized "$@"
