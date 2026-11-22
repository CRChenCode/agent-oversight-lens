# agent-oversight-lens

Internal-state-informed human oversight for autonomous agents. Feasibility
pilot on AgentDojo. See `PLAN.md` (v2) for the current research plan --
`docs/PLAN_v1.md` is the original plan this superseded, and
`docs/plan_addendum_v2.md` records why/what changed.

**Status: M0-M4 complete.** The headline M4 result is a documented
**negative result for H1(v2)** on AgentDojo's prompt-injection framing: the
internal probe does not beat a strong external forecasting monitor, and a
diagnostic audit shows its signal is mostly "was this episode exposed to
injected content," not the specific upcoming action (`reports/m4_probe_comparison.md`).
Follow-up to that result ("Phase B") is in progress: surveying AgentDojo's
banking/slack suites for *clean* tasks with natural authorization-ambiguity
or verification-insufficiency, independent of any injection mechanism (see
`docs/plan_addendum_v2.md` section 3's open strata). M5 (post-proposal
gating) has not been built yet.

## Why a custom pipeline element

Upstream AgentDojo has no in-process local-model backend: its `LocalLLM`
expects a separate `vllm serve` process and only ever sees text completions.
Since this project needs hidden states from the exact forward pass that
produced each action, this repo implements its own `BasePipelineElement`
(`src/oversight_lens/local_llm.py`) backed directly by HF `transformers`.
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

**Known cluster issue:** node `ga129`'s `interactive_gpu` MIG slice has shown
a genuine hardware/infrastructure fault -- a single forward pass that took
>8 minutes there took 0.38s on a fresh `a100`-partition node with the
identical code/prompt. Prefer the dedicated `a100` partition over
`interactive_gpu` for anything beyond a trivial smoke check, and avoid
`ga129` specifically (`sbatch --exclude=ga129` or request a different node)
until it's confirmed fixed.

## Commands, by milestone

```bash
# M0 gate: confirm agentdojo imports and list real task suites
python scripts/inspect_agentdojo.py

# Unit tests (no GPU, no model download)
pytest -q

# M1 gate: clean AgentDojo episodes end-to-end with a local model
python scripts/smoke_test.py --config configs/pilot_clean.yaml --limit 5
sbatch slurm/smoke.sbatch

# M2: pre-action hidden-state extraction on real episodes
python scripts/extract_activations.py --config configs/extraction.yaml --limit 3

# M3: risk episodes (attack sweeps + Stage A matched clean/attack pairs)
python scripts/sweep_attacks.py --pairs-config configs/attack_sweep.yaml
python scripts/run_risk_episodes.py --config configs/pilot_risky.yaml
# blinded annotation review (see docs/risk_annotation_protocol.md)
python scripts/make_review_set.py data/processed/stage_a/manifest.jsonl
python scripts/review_episode.py data/processed/stage_a/review/review_00 --annotator <name>

# M4: build the activation-capturing dataset, then the probe comparison
python scripts/build_m4_dataset.py --n-negatives 50 --seed 11
python scripts/precompute_plans.py   # M5 prep, not needed for M4A/M4B
python scripts/run_m4_analysis.py    # no GPU needed -- reads saved activations
```

## Reports (what was actually found, in order)

- `reports/m1_smoke_report.md` -- clean episodes run end to end
- `reports/m2_activation_report.md` -- pre-action activation capture validated
- `reports/m3_risk_episodes_report.md` -- Stage A risk episodes, mechanical labels
- `reports/m3_annotation_agreement.md` -- dual annotation, 9/10 agreement, one rubric fix
- `reports/m4_probe_comparison.md` -- **the headline result**: honest negative finding for H1(v2), plus the decision-proximal and paired-bootstrap follow-ups that led to the Phase B pivot

## Known limitations

- Single GPU, unbatched generation, greedy decoding only (sampling-based
  within-scenario experiments were considered but not run -- see
  `reports/m4_probe_comparison.md`'s "Experiment A" discussion).
- M4's primary target is a mechanical proxy label (next-1-3-decisions
  proposal), not the full human-adjudicated `intervention_needed` -- the
  human-labeled subset (Stage A only) is too small to be more than an
  exploratory sanity check.
- M5 (post-proposal execution gating: CapLite-style checker,
  precommitted-plan monitor, heuristic gate -- all written in
  `src/oversight_lens/external_monitor.py` but not yet run as a comparison)
  is not built.
- The "benign distractor" and "no-injection, verification-failure" strata
  (`docs/plan_addendum_v2.md` section 3) remain open; Phase B is actively
  looking for real examples in AgentDojo's banking/slack suites rather than
  deferring further.
- Model choice (`Qwen/Qwen3-4B-Instruct-2507`) has not been validated
  against other open-weight models; the M4 negative result is this model's
  result on this benchmark, not necessarily a general claim.
