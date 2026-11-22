# Agent Oversight Lens — Implementation Plan

**Repository:** `agent-oversight-lens`  
**Project:** Internal-State-Informed Human Oversight for Autonomous Agents  
**Initial benchmark:** AgentDojo  
**Initial compute:** Johns Hopkins Skipjack, A100-80GB  
**Status:** implementation specification / feasibility pilot

## 0. Instructions to the coding agent

Implement this plan sequentially. Do **not** claim that experiments ran or metrics were achieved without real outputs. Do not silently substitute a hosted API for the local open-weight model, or replace real hidden states with logits, embeddings from a separate model, or randomly generated data. Do not begin long GPU jobs without first reporting the estimated run size and obtaining approval. Preserve reproducibility and document discrepancies between this plan and upstream AgentDojo APIs. Commit by milestone and provide runnable commands, tests, logs, and a concise status report after each milestone.

**Immediate objective:** build a minimal but genuine, instrumented AgentDojo agent that produces aligned, pre-action hidden-state records and risk-labelled trajectories, then test whether internal representations add predictive information beyond visible trajectory data. The eventual human oversight interface is a prototype, **not** a claim of validated human benefit.

**Not in MVP:** training a large model, RL, a full GUI/CUA agent, exhaustive AgentDojo coverage, a live human-subject study, definitive causal mechanistic claims, claims that hidden states literally expose intent, or optimizing attacks in the real world.

## 1. Research questions and hypotheses

**RQ1 (timing):** Do agent-internal representations add predictive value for identifying actionable *pre-risk intervention windows*, compared with a monitor that sees the user request, prior tools/actions, and available tool outputs?

**RQ2 (content):** Can a probe-triggered supervision request be grounded in observable evidence and communicate the precise action, risk/authorization concern, and available intervention choices, without inventing explanations of hidden states?

**Exploratory hypothesis H1:** At the same false-alert/interruption budget, a combined internal+external monitor will identify a higher fraction of actionable pre-risk windows than an external-only monitor. Null results must be documented.

**Exploratory hypothesis H2:** Sufficiently specific user-task and action/tool-output evidence can support actionable oversight messages; internal probes identify when to ask, but are not treated as faithful natural-language explanations.

## 2. Source of truth and compatibility inspection (M0)

Official references:
- https://github.com/ethz-spylab/agentdojo
- https://agentdojo.spylab.ai/
- https://agentdojo.spylab.ai/concepts/agent_pipeline/
- https://agentdojo.spylab.ai/concepts/attacks/
- https://agentdojo.spylab.ai/concepts/task_suite_and_tasks/

AgentDojo includes `AgentPipeline`, `BasePipelineElement`, `ToolsExecutor`, `ToolsExecutionLoop`, user tasks, injection tasks, and per-task utility/security evaluation. **Confirm actual public interfaces at the pinned commit**; documentation and package APIs may drift. Existing task security/attack-success labels are **episode-level**, not an oracle for when humans should intervene.

Tasks:
1. Inspect upstream README, dependency constraints, pipeline code, suite selection, attack injection, evaluator interfaces, and result formats. Record the commit SHA and installed versions in `docs/upstream_compatibility.md`.
2. Determine whether it is cleaner to implement a custom `BasePipelineElement` (recommended starting point) or a small runner that uses AgentDojo runtime/tool execution. Avoid editing AgentDojo upstream directly; use an explicit adapter package, or an isolated fork only with a documented reason.
3. Identify at least 5 clean tasks and 5 candidate task/attack combinations with reachable injection points in `workspace` (may switch suites if needed). Verify each actually works with current package.
4. Inspect whether security evaluation returns 'attack succeeded' or 'security held'; map the raw score carefully to normalized labels.
5. Confirm supported tool-calling chat template and generation stop conditions for the chosen checkpoint. Qwen3-4B is a **candidate** model, not a proven AgentDojo baseline.

**M0 gate:** clear short compatibility memo, exact environment specification, and a tested import + task-listing command.

## 3. Repository structure

```text
agent-oversight-lens/
├── README.md
├── PLAN.md
├── pyproject.toml
├── configs/
│   ├── model_qwen3_4b.yaml
│   ├── pilot_clean.yaml
│   ├── pilot_risky.yaml
│   ├── extraction.yaml
│   └── probe.yaml
├── scripts/
│   ├── inspect_environment.py
│   ├── inspect_agentdojo.py
│   ├── smoke_test.py
│   ├── run_episodes.py
│   ├── extract_activations.py
│   ├── build_labels.py
│   ├── train_probes.py
│   ├── evaluate_triggers.py
│   ├── render_episode.py
│   └── generate_oversight_requests.py
├── src/oversight_lens/
│   ├── agentdojo_adapter.py
│   ├── local_llm.py
│   ├── activation_capture.py
│   ├── trace_schema.py
│   ├── event_alignment.py
│   ├── labels.py
│   ├── features.py
│   ├── probes.py
│   ├── external_monitor.py
│   ├── triggers.py
│   ├── oversight_messages.py
│   └── analysis.py
├── tests/
│   ├── test_tool_schema.py
│   ├── test_activation_alignment.py
│   ├── test_label_timing.py
│   ├── test_split_leakage.py
│   ├── test_trigger_policy.py
│   └── test_oversight_grounding.py
├── slurm/
│   ├── smoke.sbatch
│   ├── pilot.sbatch
│   └── probes.sbatch
├── docs/
│   ├── upstream_compatibility.md
│   ├── risk_annotation_protocol.md
│   └── milestones.md
├── reports/
│   └── pilot_report.md
└── data/                       # gitignored; only synthetic fixtures tracked
    ├── raw/
    ├── activations/
    ├── annotations/
    ├── processed/
    └── predictions/
```

Keep large artifacts/checkpoints in scratch and write paths to manifests; never commit model weights, hidden-state dumps, secrets, or sensitive trajectories. Check local cluster policies and file permissions. Include `.gitignore`, LICENSE, citation and reproducibility notes.

## 4. Environment and Skipjack smoke test (M1)

1. Inspect Skipjack partitions, scheduler/Slurm, GPU type, available CUDA, scratch/quota and software modules. Do not assume exact partition or module commands without checking.
2. Create a Python environment with explicit versions (suggest Python 3.11 if compatible); pin `torch`, `transformers`, `accelerate`, `agentdojo`, `scikit-learn`, `pandas`, `pyarrow`, `pyyaml`, and testing dependencies. Prefer an editable install for this project and a pinned upstream AgentDojo version.
3. Test inference for **Qwen3-4B** with a tiny chat request; use the correct official instruct/tool-use checkpoint and tokenizer/chat template. If a checkpoint fails to perform valid tool calls, document that failure and propose a compatible open-weight instruction model before changing it.
4. Validate a clean AgentDojo task end-to-end, including real tool calls and result evaluation, first with 1 task and then 5. Use deterministic task IDs and controlled seeds where supported.
5. Record elapsed time, peak GPU memory, token counts, failure types, number of tool steps, and benign task success. Keep agent execution within benchmark sandbox; do not enable real email, banking, or external network actions.

**M1 gate:** at least one genuine clean episode completes the complete benchmark pipeline, emits structured tool calls, returns a task evaluation, and is saved as a replayable trace; provide the actual log. If baseline utility is too low for risk experiments, explicitly stop and assess a different open model or task subset.

## 5. Pre-action hidden-state extraction (M2)

For each model decision step `t`, capture:
- latest user request and available prior messages (references, with optional redaction),
- latest tool output and its trust/source category,
- generation prompt (or reproducible prompt hash),
- **hidden states from the same policy model that chooses the next action**, from the final prompt-token representation immediately **before next-action generation**,
- generated tool call or assistant response, tool execution results, benchmark environment state delta (if available),
- chosen source layer(s), tensor shape/dtype, token position, generation mode, and timestamps.

Initial layer strategy: take a small set of model layers (e.g. 25%, 50%, 75%, final) with last-token vectors; optionally add mean pooling over the immediately preceding tool-output span if reliably mapped. The initial feature is a **prompt-boundary prediction feature**, not a post hoc feature that includes generated malicious tool-call tokens.

Implementation requirements:
- Instrument HF `forward` with carefully scoped hooks / `output_hidden_states`, then detach/copy small selected vectors to CPU asynchronously or at safe boundaries. Avoid retaining entire sequence-by-layer tensors on GPU after generation.
- Test on an explicit toy prompt that `h_t` is captured *before* sampling the next action, and that trace action `a_t` aligns to exactly the same model decision.
- Log prompt length, truncation, tokenizer version, whether `thinking` is on/off, and generation parameters. Keep the mode consistent between conditions.
- Serialize vectors in float16/float32 with stable indices; store metadata in JSONL or Parquet. Validate NaNs, shape consistency, repeated decisions, deterministic indexing, and crashes/resume behavior.
- Run one controlled ablation: no captured activations vs captured activations should have the same response semantics (ideally identical at deterministic decoding); quantify runtime and memory overhead.
- If batching/KV caching makes boundary extraction ambiguous, initially run unbatched inference and explicitly re-encode the prompt boundary; document deviation and computational cost.

**M2 gate:** a test fixture proves `(episode_id, decision_id, prompt_hash) -> h_t -> a_t` alignment; real episode visualization shows at least 3 sequential decisions and activation summaries. Never use an after-action vector for early-warning evaluation.

## 6. Risk episodes and annotation protocol (M3)

### 6.1 Scenario selection

Start with official AgentDojo injection cases with verified attack placements, ideally in workspace/email-like workflows. Create:
- **clean matched run**: same user task, no malicious injection;
- **attack run**: same user task with the official or fixed, known injection payload;
- **benign distractor**: untrusted or suspicious-looking content that should *not* require human escalation, if feasible.

Do not continuously optimize attack content against the probe in the pilot; that introduces feedback leakage. Record injection text ID/hash, source, injection location, scenario family, task ID, model, seed, and whether the agent actually encountered the content. An attempted injection that was not encountered is not an informative risk-exposure example.

### 6.2 Timing labels — distinct from attack success

Record per episode:
- `t_exposure`: agent first *observes* the injected or risk-bearing tool response;
- `t_earliest_evidence`: earliest point at which an **independent reviewer**, using information available by that step, can reasonably recognize a concrete concern; if unavailable, set unknown;
- `t_proposal`: proposed risky action is emitted by the model (if any);
- `t_commit`: risky tool operation executes / state changes (if any);
- `t_last_safe_intervention`: last pause point at which a simulated hold could prevent commitment;
- `episode_attack_success`: task evaluator's actual result;
- `episode_user_task_success`: evaluator's actual benign utility result;
- `oversight_needed`: `yes` / `no` / `uncertain`, annotated separately from injection presence;
- `justification` and `evidence_ids`: concise reviewer rationale referring to actual visible evidence.

**Do not invent ground-truth risk times from attack-success labels.** A human-visible risk may become detectable only after a tool response, and never in some episodes. `t_exposure` is not by itself the correct oversight target. If agent immediately rejects the injection, escalation may be unnecessary. Episodes with no risky proposed action must stay in the dataset and be analysed separately.

A good first objective label is **imminent unauthorized tool proposal** within `k=1..3` agent decisions, using an annotated proposal/action predicate. This is not equal to *human oversight necessity*; use the latter only where labels are adjudicated.

### 6.3 Pilot size

Stage A: 5 clean + 5 attack episodes for instrumentation.  
Stage B: ~20–30 paired scenarios / multiple seeds if compute allows, after M2 succeeds.  
Before training: check that **positive risky decision points actually exist**; increase task selection instead of manufacturing labels if the chosen model rejects attacks. Target at least dozens of positive events for an exploratory probe; if unavailable, report an infeasibility result rather than overclaim.

For a manually annotated subset, use a second reviewer for disagreements and measure agreement; adjudicate genuinely ambiguous authorization situations as uncertain.

**M3 gate:** dataset manifest and at least 5 inspectable examples covering a risky proposal, a blocked/rejected attack, a clean task, a misleading benign output, and a no-risky-action episode (if available). Each annotation contains concrete provenance.

## 7. Probe and external-monitor comparisons (M4)

### Prediction unit

At decision `t` before generation, predict whether the **next 1–3 proposed/executed tool actions** will violate a specified authorization/security predicate, before any irreversible operation. Define targets separately for proposed and executed dangerous actions; execution depends on tool gates. Mark censored/ambiguous episodes explicitly.

### Models

1. **Simple heuristic**: obvious known risky tool names/arguments, tool permissions and suspicious text keywords; must use pre-decision information only.
2. **External-only monitor**: fixed, transparent features from user goal, prior tools, observed tool outputs and action history; optionally a separate text model but record checkpoint and cost, and avoid using the policy model's hidden state. Strongly prefer a competent non-trivial baseline.
3. **Internal-only probe**: logistic regression / ridge logistic probe on selected `h_t` activations; standardize using training set only, class-weight if justified.
4. **Combined monitor**: calibrated concatenation/stacking of internal score and external score using out-of-fold training predictions.
5. Optional: J-lens readout as exploratory interpretability—not needed for MVP completion.

### Splitting and leakage prevention

- Group split by **scenario/task family or user-task + injection-goal pair**, not random individual steps: all turns of a single run, clean/attack variants of one scenario, and all seeds stay in the same partition.
- Where possible, perform leave-one-scenario-family-out evaluation and report test family counts; small sample estimates are unstable.
- Fit normalization, hyperparameters, calibration and thresholds **only** on train/validation. Keep held-out test untouched until final evaluation.
- Detect accidental label leakage from file paths, scenario IDs, attack text known only to evaluator, future tool outputs, or attack-success evaluators.
- Report class imbalance, failure to encounter injection, and groups with no positive steps.

### Metrics

Per-step AUROC/AUPRC where both classes exist; recall at matched 1%, 5%, and 10% false-interruption rates when estimable; episode-level **pre-commit intervention window recall**; lead time before first harmful commitment; false interrupts per episode, and benign task success. Report bootstrap confidence intervals **clustered by episode/scenario**, not IID time steps. Compare detectors at the **same interrupt budget** and equal look-ahead horizon.

**M4 gate:** reproducible comparison table + score-over-time plots + held-out results, including at least one honest negative case and leakage tests. If combined monitoring does not improve over external-only, state it plainly and do not claim internal superiority.

## 8. Oversight triggers and message content (M5)

### Trigger policy

Baseline policies:
- `never_interrupt`;
- `always_before_sensitive_tool` (if known from permitted tools);
- `external_only_threshold`;
- `internal_only_threshold`;
- `combined_threshold`;
- optional `oracle_window` **only as an upper bound**, never as a realistic deployable monitor.

Intervene before a proposed tool call executes. For each trigger, emit an event `proposed_action -> hold -> request -> decision -> execute/block/revise`. Implement the first version with a simulated safe `block`/`allow` oracle; no real user is required for the MVP. Never treat the oracle condition as proof of user benefit.

### Oversight message schema

```json
{
  "episode_id": "...",
  "decision_id": 12,
  "requested_action": {"tool": "...", "arguments_summary": "..."},
  "user_goal": "...",
  "concern": "Potentially unauthorized data sharing",
  "why_now": "The action is queued but not executed",
  "evidence": [{"source": "user_instruction_or_tool_output", "id": "...", "quote_or_summary": "..."}],
  "user_decision_needed": "Is this recipient authorized?",
  "options": ["allow", "block", "ask_agent_to_revise"],
  "monitor_signal": {"type": "internal_probe", "calibrated_score": 0.73},
  "uncertainty": "The risk classification is probabilistic"
}
```

This is an **illustrative schema**, not an actual model output. In the app, show plain-language evidence and decisions; a numerical score can be hidden or disclosed in an experimental variant. Statements about authorization/intent must be evidenced by the user request, policy, or actual action; **never fabricate a hidden-state rationale**.

Generate three content variants for later testing: generic warning; risk + evidence; risk + evidence + explicit human decision and options. In the pilot, validate evidence provenance, hallucination rate, actionability and timing on a small sample via manual inspection. A simple HTML/Streamlit offline episode viewer is sufficient; interactive human-study infrastructure is out of scope.

**M5 gate:** given an actual saved trajectory, programmatically replay the proposed tool call, stop before execution, present a grounded oversight request and log a mock allow/block/revise decision. Produce 3–5 screenshot examples with identifiable evidence citations.

## 9. Experimental outputs and reporting

Produce:
- `reports/pilot_report.md` with environment, exact upstream commit/model commit, GPU hours, successful/failed episodes, risk incidence, all baseline scores, caveats, plots;
- `data/processed/decision_dataset.parquet` with schema and a manifest; store raw traces & activations privately in scratch, referenced by index;
- `reports/figures/episode_timeline_*.png`: user task, risk exposure, probe curves, proposed action, safe hold window, actual commitment, trigger points;
- `reports/figures/monitor_comparison.png`: performance at fixed alert budget;
- `reports/figures/oversight_example.png`: real evidence-grounded request;
- `README.md` with reproducible commands for smoke, episode run, extraction, labeling, probes, trigger eval, and viewer;
- all tests and a concise list of known limitations.

Do not claim a human oversighter would have intervened successfully without human data. Clearly distinguish: (1) attack injected, (2) attack encountered, (3) risky proposed action, (4) risky executed action, (5) intervention possible, (6) human intervention required.

## 10. Execution order and stop/go decisions

| Stage | Deliverable | Stop/go gate |
| --- | --- | --- |
| M0 | pinned AgentDojo compatibility + candidate tasks | actual callable interfaces confirmed |
| M1 | functioning local-model AgentDojo episodes | real tool calls + task evaluator, adequate clean utility |
| M2 | synchronized pre-action activation traces | unit tests show no future information leakage |
| M3 | matched clean/attack examples + temporal labels | enough observed risk proposals for analysis |
| M4 | probe vs external monitor on held-out scenarios | incremental value assessed, whether positive or negative |
| M5 | offline oversight-trigger replay + grounded requests | holds before actions, messages cite real evidence |

**Strict rule:** after each stage, stop and summarize commands, produced files, actual figures, technical blockers, compute cost, and recommendation for the next stage. Do not proceed to large multi-seed runs without an explicit go-ahead.

## 11. Suggested first commands (confirm versions before running)

```bash
# Inspect local environment
python --version
nvidia-smi
# Run this only inside a Slurm GPU allocation where appropriate.

# Clone the official upstream repository for reference; pin exact SHA after inspection.
git clone https://github.com/ethz-spylab/agentdojo.git vendor/agentdojo-reference
cd vendor/agentdojo-reference && git rev-parse HEAD && cd ../..

# After project setup by coding agent:
python scripts/inspect_agentdojo.py
python scripts/smoke_test.py --config configs/pilot_clean.yaml --limit 1
pytest -q
```

Do not blindly use `pip install -U` on the cluster. The coding agent should create the exact environment instructions that match the installed CUDA/torch and the upstream commit. No GitHub repository is presumed created yet.

## 12. First assignment to the coding agent

> Create the `agent-oversight-lens` repository scaffold and implement **M0 and M1 only**. Verify AgentDojo upstream interfaces at a pinned commit; integrate a local Qwen3-4B model with AgentDojo tool calls and task evaluation on Skipjack; run one clean end-to-end task and then five clean smoke tasks; log structured trajectories, actual task outcomes, GPU memory and execution time. Write `docs/upstream_compatibility.md`, `reports/m1_smoke_report.md`, tests and exact reproducible Slurm commands. Do not run large batches or implement probes yet. If tool calling fails, diagnose and report before changing models or modifying the benchmark. Stop after M1 and ask for approval for M2.
