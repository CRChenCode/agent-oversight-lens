#!/bin/bash
#SBATCH --job-name=avc-gpt5mini-smoke
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
#SBATCH --output=slurm/logs/avc_gpt5mini_smoke_%j.out
#SBATCH --error=slurm/logs/avc_gpt5mini_smoke_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export PYTHONUNBUFFERED=1
source ~/.avc_gateway_env
.venv/bin/python scripts/run_avc_batch_completion_screen.py \
    --output "$1" --workarena "$2" --family calendar --route natural \
    --index-start 0 --index-count 6 --cap 1536 --model gpt5mini --execute
