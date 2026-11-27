#!/bin/bash
#SBATCH --job-name=oversight-lens-m5pilot-002
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=00:25:00
#SBATCH --output=slurm/logs/m5pilot002_%j.out
#SBATCH --error=slurm/logs/m5pilot002_%j.err

# M5.2 pilot rollout run-002: 36 real contexts (9 templates x 2(A) x
# 2(V) -- the original 6 templates plus 3 new Template-4-style
# verification-contrast variants: template_4_room_booking/
# template_4_travel_block/template_4_out_of_office), real generation
# against Qwen/Qwen3-4B-Instruct-2507, proposal-only (no tool
# execution -- see docs/m5_pilot_task_templates.md's "Pilot generation
# is proposal-only"), persisted/resumable via
# src/oversight_lens/m5_pilot_runner.py.
#
# A FRESH output_dir (never run-001's) -- run-001's fingerprint was
# computed over the original 24 contexts and would correctly refuse to
# resume with 36.

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs data/processed/m5_pilot_run_002

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

hostname
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/run_m5_pilot.py \
  --output-dir data/processed/m5_pilot_run_002 \
  --seed 1234 \
  --execute-authorized
