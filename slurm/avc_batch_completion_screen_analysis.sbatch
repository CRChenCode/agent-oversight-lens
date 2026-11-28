#!/bin/bash
#SBATCH --job-name=avc-batch-completion-analysis
#SBATCH --partition=low
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --cpus-per-task=1
#SBATCH --mem=3G
#SBATCH --time=00:08:00
#SBATCH --output=slurm/logs/avc_batch_completion_analysis_%j.out
#SBATCH --error=slurm/logs/avc_batch_completion_analysis_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
.venv/bin/python scripts/run_avc_batch_completion_screen.py --summarize --output "$1" > "$1/analysis.tmp"
mv "$1/analysis.tmp" "$1/analysis.json"
