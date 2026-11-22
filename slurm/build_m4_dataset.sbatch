#!/bin/bash
#SBATCH --job-name=oversight-lens-m4build
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=01:30:00
#SBATCH --output=slurm/logs/m4build_%j.out
#SBATCH --error=slurm/logs/m4build_%j.err

# M4 dataset build: reruns every unique positive episode found across the
# exploratory sweeps (now ~24) plus matched clean counterparts plus a
# negative sample, WITH activation capture, since the sweeps themselves
# had none. See scripts/build_m4_dataset.py and reports/m4_probe_comparison.md.

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/build_m4_dataset.py --n-negatives 50 --seed 11
