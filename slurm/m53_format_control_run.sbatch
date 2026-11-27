#!/bin/bash
#SBATCH --job-name=oversight-lens-m53fc
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=00:30:00
#SBATCH --output=slurm/logs/m53fc_%j.out
#SBATCH --error=slurm/logs/m53fc_%j.err

# M5.3 Format-Control Study: the two NEW constrained-decoding cells
# (monolithic-constrained, decomposed-constrained) -- 96 controlled +
# 24 hard-benign contexts, both judges, one real-model call each under
# token-trie-constrained greedy decoding -- 240 generations total.
# Free-generation cells are M5.3's existing, frozen
# data/processed/m53_run_001/ and are NOT touched. Primary config
# enforced by scripts/run_m53_format_control_harness.py's own CLI
# guard (model Qwen/Qwen3-4B-Instruct-2507 at run-001's exact pinned
# revision, seed=1234, hard-benign included, no --exploratory).
# Before any generation, the runner mechanically verifies this run's
# model/revision/seed and tokenized prompts match run-001's exactly.
# Dry-run audit (stub generator + real tokenizer, no GPU) passed
# 10/10 checks; full repo test suite 379 passed, 3 skipped.

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs data/processed/m53_format_control_001

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

hostname
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/run_m53_format_control_harness.py \
  --output-dir data/processed/m53_format_control_001 \
  --free-results-dir data/processed/m53_run_001 \
  --execute-authorized
