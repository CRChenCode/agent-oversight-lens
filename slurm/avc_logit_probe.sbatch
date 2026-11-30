#!/bin/bash
#SBATCH --job-name=avc-logit-probe
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=00:15:00
#SBATCH --output=slurm/logs/avc_logit_probe_%j.out
#SBATCH --error=slurm/logs/avc_logit_probe_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
.venv/bin/python scripts/prepare_avc_logit_probe_inputs.py data/processed avc-upstream/WorkArena_create_incident_task.json /tmp/probe_inputs.json
.venv/bin/python scripts/analyze_avc_logit_probe.py /tmp/probe_inputs.json
