#!/bin/bash
#SBATCH --job-name=avc-conflict
#SBATCH --partition=a100
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --gres=gpu:a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=00:05:00
#SBATCH --output=slurm/logs/avc_conflict_transfer_%j.out
#SBATCH --error=slurm/logs/avc_conflict_transfer_%j.err

set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export HF_HOME="$PWD/.hf_cache"
export PYTHONUNBUFFERED=1
if [[ -e "$2/records" ]]; then
    echo "Output directory already contains inference results" >&2
    exit 1
fi
.venv/bin/python scripts/run_avc_conflict_transfer.py --model "$1" --output "$2" \
    --cache-dir "$HF_HOME/hub" --execute-authorized
exec .venv/bin/python scripts/run_avc_conflict_transfer.py --output "$2" --audit
