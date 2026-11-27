#!/bin/bash
#SBATCH --job-name=oversight-lens-m5pilot
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=00:20:00
#SBATCH --output=slurm/logs/m5pilot_%j.out
#SBATCH --error=slurm/logs/m5pilot_%j.err

# M5.2 pilot rollout: 24 real contexts (6 templates x 2(A) x 2(V)),
# real generation against Qwen/Qwen3-4B-Instruct-2507, proposal-only
# (no tool execution -- see docs/m5_pilot_task_templates.md's "Pilot
# generation is proposal-only"), persisted/resumable via
# src/oversight_lens/m5_pilot_runner.py. This is the first authorized
# real-model invocation of scripts/run_m5_pilot.py; everything it
# calls has already been exercised end-to-end with a fake model/
# generator (tests/test_m5_pilot_routing.py, tests/test_m5_pilot_runner.py).

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs data/processed/m5_pilot_run_001

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

hostname
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/run_m5_pilot.py \
  --output-dir data/processed/m5_pilot_run_001 \
  --seed 1234 \
  --execute-authorized
