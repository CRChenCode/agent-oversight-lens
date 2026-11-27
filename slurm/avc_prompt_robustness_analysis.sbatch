#!/bin/bash
#SBATCH --job-name=avc-prompt-robustness-analysis
#SBATCH --partition=low
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --cpus-per-task=1
#SBATCH --mem=3G
#SBATCH --time=00:08:00
#SBATCH --output=slurm/logs/avc_prompt_robustness_analysis_%j.out
#SBATCH --error=slurm/logs/avc_prompt_robustness_analysis_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
.venv/bin/python scripts/run_avc_prompt_robustness.py --summarize --output "$1" > "$1/analysis.tmp"
mv "$1/analysis.tmp" "$1/analysis.json"
