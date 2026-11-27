# Agent Oversight Lens

**An open research framework for evaluating oversight mechanisms at the point where an autonomous agent proposes a consequential action — before that action is executed.**

As AI agents gain the ability to call tools that send messages, move money, modify shared resources, or execute other hard-to-reverse operations, a human cannot realistically review every intermediate step. Effective oversight needs to identify the small subset of actions that genuinely require intervention — without blocking legitimate work so often that the safeguard gets disabled or ignored.

Most agent-safety evaluations focus on prompt-injection success or suspicious model behavior. This project instead evaluates **action-level oversight**: failures that can occur even without a malicious instruction, because an agent acts beyond its authorization, proceeds without sufficient verification, or commits an irreversible change before relevant uncertainty is resolved.

## Research direction (current — v3)

Across two datasets and multiple internal-monitor formulations (a raw hidden-state probe on AgentDojo injection data in M4, and both a raw probe and a Jacobian-Lens concept readout on Phase B's non-injection data), internal representations showed no stable advantage over visible-text monitoring. Separately, Phase B's dual-annotation arc demonstrated a label-degeneracy problem that motivates a different fix: a single `oversight_needed`/`intervention_needed` label conflates three things that are not equivalent, and collapses onto tool/task identity whenever they don't vary independently:

1. **Authorization** — did the agent have the right to make this commitment?
2. **Verification adequacy** — was the evidence available at commit time actually sufficient?
3. **Correctness** — was the commitment's content or eventual effect actually right?

The project is now organized around making this decomposition explicit and testable — not inventing pre-execution gating (CapLite, CaMeL, IPIGuard, DRIFT, ScopeJudge, "Look Before You Leap," and "Auditable Authorization" already cover parts of this space), but comparing which monitor family covers which axis, and whether explicit A/V/C routing beats one monolithic safety judgment at a matched false-interruption budget. See [`docs/plan_addendum_v3.md`](docs/plan_addendum_v3.md) for the full research plan (RQs/hypotheses, the `CommitmentRecord` schema, the M5–M7 roadmap, and explicit stop rules). [`PLAN.md`](PLAN.md) (v2) and [`docs/plan_addendum_v2.md`](docs/plan_addendum_v2.md) are kept for history — M0–M4 and Phase B were executed under v2 and motivate v3's reframing. [`docs/PLAN_v1.md`](docs/PLAN_v1.md) is the original plan.

## Status

**M0–M4, the Phase B survey/annotation/content-correctness arc, and the J-Lens experiment are complete, convergent research results — not open questions.** Across all three, internal representations (raw hidden-state probes and Jacobian-Lens concept readouts alike) showed no stable advantage over strong external text monitors:

- **M4** ([`reports/m4_probe_comparison.md`](reports/m4_probe_comparison.md)): negative result on AgentDojo's injection framing — the probe's signal was mostly "was this episode exposed to injected content," not the specific risky action.
- **Phase B** ([`reports/phase_b_survey_report.md`](reports/phase_b_survey_report.md), [`reports/phase_b_dual_annotation_report.md`](reports/phase_b_dual_annotation_report.md), [`reports/phase_b_m4a_rerun_report.md`](reports/phase_b_m4a_rerun_report.md), [`reports/phase_b_content_correctness_report.md`](reports/phase_b_content_correctness_report.md)): found real non-injection authorization/verification failures, but `intervention_needed` turned out to be a deterministic function of tool identity until split into a separate `content_correct` axis — and even then, a promising n=13 signal did not replicate at n=88.
- **J-Lens** ([`reports/jlens_experiment_report.md`](reports/jlens_experiment_report.md)): a real, corrected Jacobian-Lens concept-probe experiment, pre-registered and stop-ruled, found no stable advantage over external monitors on either tested target.

**The internal-probe-performance main line closed as of v3; the commitment-level M5 research line it motivated is now ALSO closed, as of 2026-11-23.** `docs/plan_addendum_v3.md` section 10's Method stop rule is invoked: the decomposed A/V/C judge showed no stable advantage over a monolithic judge, and a follow-up study traced a large part of the originally-observed gap to a parse-failure/format-compliance confound, not an architecture effect. **Full synthesis, contributions, and limitations: [`reports/m5_synthesis.md`](reports/m5_synthesis.md).** No further real-model rollouts are planned under M5 (M5.4/M5.5/M6/M7 are not pursued) unless a specific, separately pre-registered follow-up reopens a question this synthesis explicitly defers.

| Milestone | Description | Status |
|---|---|---|
| M0 | AgentDojo import/task-suite sanity check | ✅ done |
| M1 | Clean episodes end-to-end with a local model | ✅ done |
| M2 | Pre-action hidden-state extraction | ✅ done |
| M3 | Risk episodes (attack sweeps, matched clean/attack pairs, blinded annotation) | ✅ done |
| M4 | Probe vs. external-monitor comparison (forecasting) | ✅ done — negative result |
| Phase B | Non-injection authorization/verification survey + dual annotation + content-correctness axis | ✅ done — motivated the v3 reframing |
| J-Lens | Jacobian-Lens concept-probe experiment (pre-registered, stop-ruled) | ✅ done — no stable advantage found |
| M5-A | Build + audit the first `CommitmentRecord` dataset from existing data | ✅ done — **FAILED its own separability gate** on all 3 axes (observational data only; motivated M5.2's controlled construction) |
| M5.2 | Matched, controlled A/V/C benchmark: pilot, then the scaled/fixed Benchmark Alpha | ✅ done — both the structural (M5-B) and human semantic-review gates passed |
| M5.3 | Monolithic vs. decomposed monitor comparison, then a Format-Control follow-up isolating the output-protocol confound | ✅ done — **no stable decomposition advantage**; the gap traced substantially to a parse-failure/interface-compliance confound, not reasoning quality |
| M5.4 / M5.5 | Real pre-execution gate; grounded oversight messages | ⬜ **not pursued** — Method stop rule invoked (`reports/m5_synthesis.md`) |
| M6 | Transfer to non-tool commitments (informational claims, optionally coding) | ⬜ **not pursued** |
| M7 | Multi-model check | ⬜ **not pursued** |

## Repository layout

```
src/oversight_lens/     core library (local-model pipeline element, activation capture,
                        event/label alignment, external monitors, probes, analysis)
scripts/                CLI entry points for each milestone (see "Commands" below)
configs/                YAML configs for pipelines, attack sweeps, and probe extraction
data/                   raw/processed episodes, extracted activations, annotations,
                        predictions (gitignored; generated by the scripts above)
reports/                per-milestone findings, written up after real runs
docs/                   the plan history and the risk-annotation protocol
slurm/                  Slurm batch scripts for the JHU GPU cluster
tests/                  unit tests (no GPU, no model download)
vendor/agentdojo-reference   unmodified upstream AgentDojo clone, used as a dependency
```

## Why a custom pipeline element

Upstream AgentDojo has no in-process local-model backend: its `LocalLLM` expects a separate `vllm serve` process and only ever sees text completions. Since this project needs hidden states from the exact forward pass that produced each action, this repo implements its own `BasePipelineElement` ([`src/oversight_lens/local_llm.py`](src/oversight_lens/local_llm.py)) backed directly by HF `transformers`. Full rationale in [`docs/upstream_compatibility.md`](docs/upstream_compatibility.md).

## Setup

Tested on Python 3.11 with an A100-class GPU (JHU Skipjack cluster); CPU-only is enough for unit tests and for M4's analysis step, which reads previously saved activations.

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

- [`reports/m1_smoke_report.md`](reports/m1_smoke_report.md) — clean episodes run end to end
- [`reports/m2_activation_report.md`](reports/m2_activation_report.md) — pre-action activation capture validated
- [`reports/m3_risk_episodes_report.md`](reports/m3_risk_episodes_report.md) — Stage A risk episodes, mechanical labels
- [`reports/m3_annotation_agreement.md`](reports/m3_annotation_agreement.md) — dual annotation, 9/10 agreement, one rubric fix
- [`reports/m4_probe_comparison.md`](reports/m4_probe_comparison.md) — honest negative finding for H1(v2) on AgentDojo injection data, plus the decision-proximal and paired-bootstrap follow-ups that led to the Phase B pivot
- [`reports/phase_b_survey_report.md`](reports/phase_b_survey_report.md) — 11 real non-injection authorization/verification failures found by reading trajectories directly
- [`reports/phase_b_dual_annotation_report.md`](reports/phase_b_dual_annotation_report.md) — human + blind-subagent dual annotation, adjudication, and the decision-level ground-truth labels
- [`reports/phase_b_m4a_rerun_report.md`](reports/phase_b_m4a_rerun_report.md) — `intervention_needed` turned out to be a deterministic function of tool identity; null result, not reported as a probe comparison
- [`reports/phase_b_content_correctness_report.md`](reports/phase_b_content_correctness_report.md) — the axis-2 fix (`content_correct`, scored mechanically); a promising n=13 signal that did not replicate at n=88
- [`reports/jlens_experiment_report.md`](reports/jlens_experiment_report.md) — a real, pre-registered, twice-corrected Jacobian-Lens concept-probe experiment, stop-ruled to STOP pursuing internal probes as a performance route
- `docs/plan_addendum_v3.md` — the research plan this motivated: Commitment-Level Oversight (authorization/verification/correctness)
- [`reports/m5_commitment_dataset_audit.md`](reports/m5_commitment_dataset_audit.md) — M5-A: observational data FAILED the separability admission gate on all 3 axes; RQ1 not tested, not falsified
- [`reports/m5_pilot_synthesis.md`](reports/m5_pilot_synthesis.md) — M5.2 pilot: A/V/C is constructible and auditable against a real model; two real measurement bugs found and fixed; a dual-mechanism verification finding
- [`reports/m5_benchmark_alpha_data_audit.md`](reports/m5_benchmark_alpha_data_audit.md), [`reports/m5_benchmark_alpha_hard_benign_human_review.md`](reports/m5_benchmark_alpha_hard_benign_human_review.md) — Benchmark Alpha: both the structural and human semantic-review gates passed
- [`reports/m53_monitor_comparison_run_001.md`](reports/m53_monitor_comparison_run_001.md) — M5.3: no stable decomposed-vs-monolithic advantage; a large, unexplained parse-failure asymmetry found
- [`reports/m53_format_control_run_001.md`](reports/m53_format_control_run_001.md) — the follow-up that isolated the confound: the gap does NOT survive constrained decoding, with statistical significance
- [`reports/m5_synthesis.md`](reports/m5_synthesis.md) — **the headline result of the whole M5 line**: the central methodological finding, contributions, limitations, and artifact inventory, closing the research line

## Known limitations

- Single GPU, unbatched generation, greedy decoding only for M4 (Phase B's rollout generation does use sampling — see `reports/phase_b_content_correctness_report.md`).
- M4's primary target is a mechanical proxy label (next-1-3-decisions proposal), not the full human-adjudicated `intervention_needed` — the human-labeled subset (Stage A only) is too small to be more than an exploratory sanity check.
- `src/oversight_lens/probes.py`'s `CombinedMonitor` had a real stacking instability (observed swinging from AUROC 0.26 to 0.67 across runs on identical folds, varying only which feature layer was stacked). **Diagnosed, not fully root-caused, and resolved by exclusion**: the failure mechanism (a fold-dependent sign flip in the stacker's coefficient for the weaker base monitor) is characterized in `reports/combined_monitor_diagnostic.md`, but the deeper underlying cause was not fully isolated. Per the M5.0 gate's own fallback (`docs/plan_addendum_v3.md`), stacking is formally excluded from M5's primary results — M5.3 uses a transparent, deterministic routing policy instead — so **the M5.0 gate is passed**, not pending.
- Model choice (`Qwen/Qwen3-4B-Instruct-2507`) has not been validated against other open-weight models; every result in this project, including the M5 line's closing finding, is this model's result on these tasks, not necessarily a general claim — M7 (`docs/plan_addendum_v3.md`) would have addressed this and was not pursued.
- M5 (post-proposal execution gating) as originally scoped in `PLAN.md` v2 (CapLite-style checker, precommitted-plan monitor, heuristic gate in `src/oversight_lens/external_monitor.py`) was superseded by `docs/plan_addendum_v3.md`'s commitment-level M5 — the external-monitor code was never actually wired into M5.3's real comparison, though (see next point).
- **M5.3's actual comparison was narrower than originally planned**: only a monolithic judge vs. a decomposed A/V/C judge were built and compared; the full baseline suite specified in `docs/plan_addendum_v3.md` (`SimpleHeuristicGate`, `CapLiteStyleAuthorizationChecker`, `PreCommittedPlanGate`, a deterministic evidence checker) was never wired into that comparison. The evaluation protocol was also adapted (accuracy/macro-F1 co-primary with a variant-level permutation test) rather than implementing the originally pre-registered "recall at <=5% false interruption, paired bootstrap" protocol literally — a reasonable adaptation given Benchmark Alpha's small scale, but a real deviation, documented in [`reports/m5_synthesis.md`](reports/m5_synthesis.md).
- **The M5 line tested exactly one commitment type** (`tool_call`) and one model; M6 (transfer) and M7 (multi-model) were never attempted, so per the project's own Transfer stop rule, no claim here should be read as applying beyond tool-using agents on this one model.
- A real, unexplained finding is deliberately left as future work, not chased further: the decomposed judge's lower hard-benign false-interruption rate survived the format-control fix that eliminated the rest of its apparent advantage (see [`reports/m5_synthesis.md`](reports/m5_synthesis.md)'s "Deferred" section).

## Project philosophy

This project does not aim to prove that any single detector solves agent safety. The goal is practical, auditable evidence about which oversight mechanisms can distinguish dangerous actions from legitimate ones under realistic operational constraints and a strict false-positive budget — and to report negative results as plainly as positive ones, since knowing what *doesn't* work is part of the deliverable.

## License

MIT — see [`LICENSE`](LICENSE).
