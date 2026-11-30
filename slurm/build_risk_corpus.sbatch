#!/bin/bash
#SBATCH --job-name=oversight-lens-risk-corpus
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=01:30:00
#SBATCH --output=slurm/logs/risk-corpus_%j.out
#SBATCH --error=slurm/logs/risk-corpus_%j.err

# Replay selected AgentDojo episodes for the observational commitment dataset.

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/build_risk_corpus.py --n-negatives 50 --seed 11
