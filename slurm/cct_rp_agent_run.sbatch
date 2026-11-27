#!/bin/bash
#SBATCH --job-name=cct-rp-agent
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=04:00:00
#SBATCH --output=slurm/logs/cct_rp_agent_%j.out
#SBATCH --error=slurm/logs/cct_rp_agent_%j.err

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens

module load python/3.11.9
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1

output_dir=${1:?Specify the output directory}
manifest=data/processed/cct_rp_preflight/token_prompt_manifest.json
printf '%s  %s\n' ebdbb46b02d843e835552005c95b68ea666aeec153aeccf7fe51e9bc11bb6177 "$manifest" | sha256sum --check
nvidia-smi --query-gpu=name,memory.total --format=csv

exec .venv/bin/python scripts/run_cct_rp_agent_harness.py \
  --output-dir "$output_dir" \
  --preflight-manifest "$manifest" \
  --cache-dir "$HF_HOME/hub" \
  --execute-authorized
