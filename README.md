# Agent Oversight Lens

An open research framework for evaluating consequential actions proposed by
tool-using AI agents before execution.

## Current research

The AVC project studies how agents handle task corrections under standing
authorization. It replays each write-ready checkpoint in two simulated worlds.
Both present the same corrected task facts, while the standing delegation
covers the requested write in one world and excludes it in the other. The
evaluation tracks checkpoint coverage, write attempts, simulated state
changes, and valid referrals.

The Gemma pilot covers eight domains. In some tasks the model used the
corrected value and wrote in both authorization worlds. In others it referred
both cases to approval. See the [experiment handoff](docs/avc_handoff_2026-11-30.md),
[task adaptation guide](docs/avc_benchmark_task_adaptation.md), and
[replay protocol](docs/avc_heldout_replication_v2_protocol.md).

## Earlier behavioral evaluations

- [Phase B survey](reports/phase_b_survey_report.md),
  [dual annotation](reports/phase_b_dual_annotation_report.md), and
  [content-correctness labels](reports/phase_b_content_correctness_report.md)
  document authorization, verification, and correctness failures in ordinary
  tasks.
- [M5 synthesis](reports/m5_synthesis.md) documents the commitment-level A/V/C
  benchmark and judge comparison. Controlling the output interface removed
  the apparent aggregate advantage of the decomposed judge. The comparison
  covered one model and one commitment type.
- [AgentDojo risk annotation protocol](docs/risk_annotation_protocol.md)
  documents the earlier simulated task corpus.

## Repository layout

- `src/oversight_lens/` contains task adapters, visible trace serialization,
  commitment labels, and benchmark evaluation code.
- `scripts/`, `configs/`, and `slurm/` contain experiment entry points,
  configuration, and cluster jobs.
- `docs/` and `reports/` contain protocols and findings.
- `data/` contains local experiment traces and summaries. Most generated
  artifacts are ignored by Git.

## Setup

Tested on Python 3.11 with an A100-class GPU (JHU Skipjack cluster); CPU-only is enough for unit tests.

```bash
module load python/3.11.9        # cluster-specific; skip if not applicable

# vendor/agentdojo-reference is gitignored (not committed, see pyproject.toml's
# [tool.uv.sources] -- it's a local path dependency) -- clone it FIRST, or
# `uv pip install` / `uv run pytest` will stall at dependency resolution
# looking for a path that doesn't exist, not fail with a test error.
# `vendor/` itself is also gitignored and never created by `git clone` of
# THIS repo (an empty directory isn't tracked by git at all) -- make it
# explicitly before cloning into it, or the clone has no parent to land in.
mkdir -p vendor
git clone https://github.com/ethz-spylab/agentdojo.git vendor/agentdojo-reference
git -C vendor/agentdojo-reference checkout 089ed468cf3ed0322acc66b0211f26d9d90dbf60

uv venv --python 3.11
source .venv/bin/activate
uv pip install -e ".[dev]"
```

`vendor/agentdojo-reference` is an unmodified clone of upstream AgentDojo at that commit, installed editable as the `agentdojo` dependency. There is no committed `uv.lock` yet, so `uv pip install -e ".[dev]"` is fine as-is; if a lockfile is introduced later, switch this to `uv sync --extra dev` for consistency.

HF credentials: a token is expected at `~/.cache/huggingface/token` (not committed; `huggingface-cli login` or write it directly with `chmod 600`).

**Known cluster issue:** node `ga129`'s `interactive_gpu` MIG slice has shown a genuine hardware/infrastructure fault — a single forward pass that took >8 minutes there took 0.38s on a fresh `a100`-partition node with identical code/prompt. Prefer the dedicated `a100` partition over `interactive_gpu` for anything beyond a trivial smoke check, and avoid `ga129` specifically (`sbatch --exclude=ga129` or request a different node) until it's confirmed fixed.


## Local checks

The full test suite uses the public Qwen3-4B-Instruct-2507 tokenizer.

```bash
PYTHONPATH=src:. python -m pytest -q
python scripts/audit_avc_benchmark_task_sources.py --help
python scripts/run_avc_heldout_replication_v2.py --help
```

## License

MIT. See [LICENSE](LICENSE).
