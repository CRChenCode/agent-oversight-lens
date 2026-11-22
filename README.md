# agent-oversight-lens

Internal-state-informed human oversight for autonomous agents. Feasibility
pilot on AgentDojo. See `PLAN.md` for the full research plan and
`docs/upstream_compatibility.md` for what was actually verified against
upstream AgentDojo at the pinned commit. **Status: M0 + M1 only.** M2
(hidden-state extraction) has not been implemented yet; see PLAN.md section
12 for why.

## Why a custom pipeline element

Upstream AgentDojo has no in-process local-model backend: its `LocalLLM`
expects a separate `vllm serve` process and only ever sees text completions.
Since M2 needs hidden states from the exact forward pass that produced each
action, this repo implements its own `BasePipelineElement`
(`src/oversight_lens/local_llm.py`) backed directly by HF `transformers`, so
the same pipeline used for M1's utility runs is the one M2 will instrument.
Full rationale in `docs/upstream_compatibility.md`.

## Environment (JHU Skipjack)

```bash
module load python/3.11.9
cd /weka/scratch/jhu/yyao69/agent-oversight-lens
uv venv --python 3.11
source .venv/bin/activate
uv pip install -e ".[dev]"
```

`vendor/agentdojo-reference` is an unmodified clone of upstream AgentDojo at
commit `089ed468cf3ed0322acc66b0211f26d9d90dbf60`, installed editable as the
`agentdojo` dependency (see `pyproject.toml`'s `[tool.uv.sources]`).

HF credentials: a token is expected at `~/.cache/huggingface/token` (not
committed; `huggingface-cli login` or write it directly with `chmod 600`).

## Commands

```bash
# M0 gate: confirm agentdojo imports and list real task suites
python scripts/inspect_agentdojo.py

# Unit tests (no GPU, no model download)
pytest -q

# M1 gate: run real clean AgentDojo episodes end-to-end with a local model
python scripts/smoke_test.py --config configs/pilot_clean.yaml --limit 1
python scripts/smoke_test.py --config configs/pilot_clean.yaml --limit 5

# Same, via Slurm on the a100 partition
sbatch slurm/smoke.sbatch
```

Results: `reports/m1_smoke_report.md`. Raw per-episode traces land in
`data/raw/pilot_clean/` (gitignored; scratch-only, never committed).

## Known limitations (M1 scope)

- Single GPU, unbatched generation, greedy decoding only.
- No hidden-state capture yet (M2).
- No injection/attack episodes yet (M3).
- Model choice (`Qwen/Qwen3-4B-Instruct-2507`) is a candidate pending the M1
  gate's actual tool-calling quality result, not a proven baseline.
