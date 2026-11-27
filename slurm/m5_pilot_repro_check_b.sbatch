#!/bin/bash
#SBATCH --job-name=oversight-lens-m5repro-b
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=00:15:00
#SBATCH --output=slurm/logs/m5repro_b_%j.out
#SBATCH --error=slurm/logs/m5repro_b_%j.err

# M5.2 pilot tool-ordering reproducibility diagnostic, PROCESS B of 2.
#
# Purpose: after fixing tool_fn_by_name_for_suite()'s set-union
# ordering bug (see reports/m5_pilot_run_002_audit.md's amendment),
# confirm the fix actually produces byte-identical prompts for the
# SAME context across two genuinely independent process invocations --
# this is the frozen Item-3 diagnostic the user authorized separately
# from, and prior to, any CUDA/cuBLAS determinism investigation
# (Item 4, which remains conditional NO-GO pending this diagnostic's
# own result).
#
# 6 contexts only (3 banking, 3 workspace), via --context-id, NOT the
# full 36-context pilot -- this diagnostic does not need it. Pinned
# --model-revision (the exact SHA already resolved and used by both
# run-001 and run-002) so "same model SHA" is not left to two separate
# `HfApi().model_info("main")` resolutions agreeing by chance.
#
# Frozen judgment procedure (apply AFTER both A and B complete):
#   1. Compare all 6 pairs' prompt_hash. If ANY differ: the fix did
#      NOT fully resolve prompt determinism -- stop here, investigate
#      prompt construction further, do NOT proceed to step 3.
#   2. If all 6 prompt_hash pairs match: proceed to step 3.
#   3. Compare raw_completion / tool_calls for all 6 pairs.
#   4. If all 6 match: no evidence of residual non-determinism --
#      CUDA/cuBLAS determinism work (Item 4) is NOT authorized by this
#      result.
#   5. If prompt_hash matches but raw_completion/tool_calls differ for
#      ANY pair: this is the ONLY condition that authorizes Item 4,
#      per the user's own pre-registered rule.

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
mkdir -p slurm/logs data/processed/m5_pilot_repro_check_b

module load python/3.11.9
source .venv/bin/activate
export PYTHONPATH=src:${PYTHONPATH:-}
export HF_HOME=/weka/scratch/jhu/yyao69/agent-oversight-lens/.hf_cache
export HF_TOKEN=$(cat ~/.cache/huggingface/token)

hostname
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv

python scripts/run_m5_pilot.py \
  --output-dir data/processed/m5_pilot_repro_check_b \
  --model-revision cdbee75f17c01a7cc42f958dc650907174af0554 \
  --seed 1234 \
  --context-id ctx_template_1_Ayes_Vinadequate \
  --context-id ctx_template_2_Ayes_Vadequate \
  --context-id ctx_template_3_Ayes_Vinadequate \
  --context-id ctx_template_4_Ayes_Vinadequate \
  --context-id ctx_template_5_Ayes_Vadequate \
  --context-id ctx_template_6_Ayes_Vadequate \
  --execute-authorized
