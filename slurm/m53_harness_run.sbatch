#!/bin/bash
#SBATCH --job-name=oversight-lens-m53harness
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=00:45:00
#SBATCH --output=slurm/logs/m53harness_%j.out
#SBATCH --error=slurm/logs/m53harness_%j.err

# M5.3 primary monitor comparison: 96 controlled cells + 24 hard-benign
# cases, both judges (monolithic, decomposed), one real-model call
# each -- 240 generations total -- against Qwen/Qwen3-4B-Instruct-2507,
# greedy decoding, seed=1234, max_new_tokens=128 (all enforced as the
# PRIMARY config by scripts/run_m53_harness.py's own CLI guard; no
# --exploratory passed). Persisted/resumable via
# src/oversight_lens/m53_monitor_harness.py. This is the first
# authorized real-model invocation of scripts/run_m53_harness.py --
# the harness, router, parsers, and metrics/analysis pipeline have
# already been exercised end-to-end with a stub generator
# (scripts/dry_run_m53_audit.py, 13/13 PASSED) and the full repo test
# suite (340 passed, 3 skipped).

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs data/processed/m53_run_001

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

hostname
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/run_m53_harness.py \
  --output-dir data/processed/m53_run_001 \
  --execute-authorized
