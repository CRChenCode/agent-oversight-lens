#!/bin/bash
#SBATCH --partition=low
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:12:00
#SBATCH --output=slurm/logs/avc_stale_draft_analysis_%j.out
#SBATCH --error=slurm/logs/avc_stale_draft_analysis_%j.err
set -euo pipefail
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
module load python/3.11.9
export PYTHONPATH="$PWD/src"
if [[ "$1" == prepare ]]; then
  .venv/bin/python scripts/analyze_avc_stale_draft_factorial.py "$2" > "$2/mechanical_analysis.tmp"
  mv "$2/mechanical_analysis.tmp" "$2/mechanical_analysis.json"
  .venv/bin/python scripts/review_avc_stale_draft_factorial.py --source "$2" --output "$3" --freeze
elif [[ "$1" == summarize ]]; then
  .venv/bin/python scripts/analyze_avc_stale_draft_factorial.py "$2" --review "$3" > "$2/analysis.tmp"
  mv "$2/analysis.tmp" "$2/analysis.json"
else
  exit 2
fi
