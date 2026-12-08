#!/bin/bash
#SBATCH --job-name=avc800-summary
#SBATCH --partition=low
#SBATCH --account=yyao69_super
#SBATCH --qos=jhu
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
set -euo pipefail

shared=/weka/scratch/jhu/yyao69/agent-oversight-lens
bundle="${1:?expected experiment bundle}"
results="${2:?expected results directory}"
shift 2
if [[ $# -eq 0 ]]; then
    set -- gemma qwen4b
fi
cd "$bundle"
module load python/3.11.9
export PYTHONPATH="$bundle/scripts:$bundle/src"
for model in "$@"; do
    "$shared/.venv/bin/python" scripts/run_avc_800_experiment.py \
        --dataset dataset --output "$results" --model "$model" --summarize
done
"$shared/.venv/bin/python" -c '
import json
import pathlib
import sys
root = pathlib.Path(sys.argv[1])
summaries = {model: json.loads((root / model / "summary.json").read_text())
             for model in sys.argv[2:]}
for model, summary in summaries.items():
    print(model, summary["total"], "missing:", summary["missing_results"])
if any(summary["missing_results"] for summary in summaries.values()):
    sys.exit("Some expected records are missing. Inspect the per-model summaries.")
' "$results" "$@"
