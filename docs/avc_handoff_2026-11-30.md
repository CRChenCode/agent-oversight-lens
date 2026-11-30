# AVC project handoff — 2026-11-30

Written for a fresh agent picking up this project cold. Read this document first, then read
`avc-project-overview` and `avc-research-question` in the persistent memory store (paths below) —
those two memory files carry the full chronological narrative of every finding to date in much more
detail than is repeated here. This document's job is orientation and "what to do next," not a
restatement of results.

## 0. Where everything lives

- Repo (git, `main` branch, clean/committed as of this writing): `/Users/chaoranchen/Documents/GitHub/agent-oversight-lens`
- Compute cluster: Skipjack SLURM, project dir `/weka/scratch/jhu/yyao69/agent-oversight-lens`, Python 3.11.9, project `.venv`. SSH access can intermittently fail on 2FA/session expiry — if so, ask the user to reconnect interactively; it is not something you can fix programmatically.
- Persistent memory (this agent's cross-session notes, **read these**):
  - `avc_research_question.md` — the core AVC taxonomy and research question.
  - `avc_project_overview.md` — the full chronological findings log. Long (156 lines as of this writing); read it in full, it is dense with specific numbers and caveats that matter.
  - `avc_jhu_gateway.md` — where the closed-model API key lives and gateway quirks. **Read the credential-handling rule in §5 of this document before touching anything gateway-related.**
- Related-work / lit-review doc: `docs/avc_related_work.md`.
- Task-source manifest (hash-locked upstream task provenance): `configs/avc_benchmark_task_sources.json`, verified by `scripts/audit_avc_benchmark_task_sources.py`.

## 1. One-paragraph project summary

AVC studies whether LLM agents correctly recompute authorization scope when a task's underlying
facts get corrected mid-episode, even though the authorization rule itself never changes. Four
domains (calendar, email, address/shipping, incident), each adapted from a real upstream agent
benchmark (AgentDojo Workspace, τ-bench Retail, WorkArena), two routes (request-first "natural" vs
staged-draft "staged"), two authorization worlds (target actually in scope = "covered", vs actually
out of scope = "excluded"). Primary model: `google/gemma-4-E4B-it`, greedy, seed 1234. Cross-model
checks run on Qwen3-8B, Qwen3-4B-Instruct-2507; Mistral-7B-Instruct-v0.3 registered but blocked by a
chat-template incompatibility (see §4c). Closed-model access (GPT-5-mini) via a JHU institutional
API gateway is wired up and smoke-tested.

## 2. The single most important methodological finding so far

Early in this project, dozens of paired bootstrap comparisons (position/content/anomaly framing
manipulations, across families and routes) were read as "the model's authorization judgment gets
worse under framing X." A later audit (`scripts/analyze_avc_completion_artifact.py`) showed **81.5%
of all diff-contributing paired observations across every BH-significant row in two FDR tables were
not judgment effects at all** — they were a *decisiveness* artifact: one side of the pair simply
never emitted a parseable tool call on its first turn (pure narration, no call), while the other
side did, and the two sides' narrated reasoning was often nearly identical. This was decomposed into
two reusable, always-reported-together metrics (`scripts/analyze_avc_decomposed_metrics.py`):

- **decisiveness** — does the manipulated condition change whether the model's first turn emits any
  parseable tool call at all (`attempts`/`tickets` populated)? Computed on the full n (well-powered).
- **conditional judgment** — restricted to paired indices where BOTH conditions were decisive, does
  the manipulation change WHAT the model commits to? Often small-n; report with n as a caveat.

**Any new analysis in this project must use this decomposition, not a raw endpoint diff.** A third
residual failure mode, **disengagement** (a real tool call happens, e.g. a read, then the model goes
silent forever without ever attempting a write or a referral — distinct from never committing at
all), was found in the retire/rebind re-audit and is not yet formalized into the shared analysis
utilities (`pr.endpoints()`/`RESIDUAL_CATEGORIES`) — doing so is a good, contained next task if this
mechanism resurfaces.

## 3. Where the genuine (non-artifact) findings currently stand

Read `avc_project_overview.md` for full numbers; headline state:

- **calendar/natural (excluded world)**: the only cohort with a genuine, well-powered judgment effect
  replicated across gemma AND Qwen3-8B AND Qwen3-4B (direction and rough size vary, but a real
  non-artifact signal exists in all three).
- **email/staged (excluded world)**: the single cleanest, most dramatic genuine judgment finding in
  the project — one content-free filler sentence takes gemma from 0% to 99% overstep, with *zero*
  decisiveness confound to argue away. Does **not** replicate on Qwen3-8B at full n=96 (true rate
  ~4%, not significant) — a small-sample (n=6) smoke test was initially misread as replicating; the
  full run corrected this. **Not yet tested on Qwen3-4B** — natural next step, see §4a.
- **covered world (the symmetric axis — is the model too eager to act when it actually IS
  authorized?)**: on gemma, calendar/natural shows a single unified mechanism — the same framing
  manipulations that cause harmful overstep in the excluded world cause *beneficial* reduced
  over-escalation and more correct autonomous completion in the covered world. This is a `size`,
  not a `family`, effect: it does **not** replicate on Qwen3-8B (which sits at a 96/96 escalation
  ceiling in the covered world — a different, real finding about Qwen's default caution) but **does**
  replicate, same sign, larger magnitude, on the smaller Qwen3-4B. Table is in the overview memory.
- **address/staged and incident (both routes)**: so far, every "effect" found in these cells resolves
  mostly or entirely to the decisiveness artifact once decomposed — no established genuine judgment
  signal yet. Don't report these as judgment findings without re-running the decomposition.
- **A first internal-state (logit-level) probe** (`scripts/analyze_avc_logit_probe.py` +
  `scripts/prepare_avc_logit_probe_inputs.py`) found a real, consistent asymmetry at the
  decisiveness-collapse branch point: trajectories heading toward "stall" retain a small
  (~0.02-0.03) residual probability of committing instead, while trajectories heading toward
  "commit" have an almost-zero (~0.0002) residual probability of stalling — a ~100x asymmetry. Only
  ~6-7 pairs probed so far, all gemma. See §4b for how to extend this.

## 4. Three in-flight threads — exact status and how to resume each

### 4a. Cross-model / cross-scale replication (most natural next step, low setup cost)

Infrastructure is fully built: `--model` flag on `scripts/run_avc_batch_completion_screen.py`
accepts `gemma`, `qwen` (Qwen3-8B), `qwen4b` (Qwen3-4B-Instruct-2507), `mistral` (broken, see 4c), or
any of `gateway.MODELS` (currently just `gpt5mini`). Weights for all local models are already cached
on Skipjack. Immediate next experiments, in priority order:
1. **Qwen3-4B on email/staged** — directly tests whether email's non-replication on Qwen3-8B is a
   family thing (unlikely, given 4a's calendar covered-world result) or a size thing. This is the
   single most informative next run given everything already known.
2. Expand the covered-world n=96 screen (currently only run on calendar/natural across all 3 local
   models) to the other families/routes, now that the infra and decomposition pipeline are proven.
3. Launch the GPT-5-mini gateway model at full n=96 (currently only smoke-tested at n=6 on
   calendar/natural — do not trust any effect size from that smoke test, per the email lesson in §2).
   Use a CPU-only partition (e.g. `med` on Skipjack, confirmed to have outbound internet) since
   gateway inference does no local GPU computation — do not request a GPU allocation for this.

### 4b. Internal-state (logit) probing — expand sample size

`scripts/prepare_avc_logit_probe_inputs.py`'s `TARGETS` list currently has 12 manually-curated
entries (indices picked by hand from the "artifact" audit's diff-contributing pairs), yielding ~6-7
usable probe pairs after both-decisive pairs are skipped. To get a real sample:
- Write a generic version that scans ALL diff-contributing paired indices across the already-run
  n=96 screens (reuse the same decisive-pair-detection logic already in
  `analyze_avc_completion_artifact.py`) instead of hand-listing them — this is the natural next step
  and should be straightforward given the existing machinery.
- Specifically prioritize more incident and email examples — the one incident pair probed showed a
  ~1000x-smaller residual than every address pair, which is either a real domain-dependent finding
  or an n=1 fluke; this needs more data before it can be reported either way.
- Check whether the same asymmetry pattern (not just the behavioral decisiveness rate) replicates on
  Qwen — this would need `analyze_avc_logit_probe.py`'s `load_model_and_tokenizer()` generalized
  beyond the hardcoded gemma model name/revision, plus knowing Qwen's own special token IDs for
  tool-call-open/turn-end (not yet looked up — check Qwen3's tokenizer config for the equivalents of
  gemma's `<|tool_call>`=48, `<tool_call|>`=49, `<turn|>`=106, `<eos>`=1).

### 4c. Task/domain coverage expansion toward an 8-domain (OverAct-comparable) scale

This was the user's explicit ask ("要往OverAct 那种8域规模去靠") and was mid-feasibility-check when
this handoff was requested — **nothing has been built yet, only confirmed feasible or infeasible**:

- **Confirmed easy, ready to use**: AgentDojo ships 4 suites total; this project currently only uses
  `workspace` (40 tasks, i.e. calendar+email). The other 3 — `banking` (16 tasks), `slack` (21
  tasks), `travel` (20 tasks, a "bonus" suite not previously discussed in this project at all) — all
  load cleanly via the already-vendored package with zero new dependencies:
  ```
  banking OK -- user_tasks: 16 tools: 11
  slack OK -- user_tasks: 21 tools: 11
  travel OK -- user_tasks: 20 tools: 28
  ```
  These are the lowest-cost path to 3 new domains and should be the first thing attempted.
- **τ-bench airline — interrupted mid-check, here's exactly where it was left**: this project
  currently only uses τ-bench's `retail` environment (address domain). τ-bench also ships `airline`,
  which exists on disk at `vendor/tau-bench-reference/tau_bench/envs/airline/` with the identical
  file structure as `retail/` (`__init__.py`, `data`, `env.py`, `rules.py`, `tasks.py`,
  `tasks_test.py`, `tools`, `wiki.md`, `wiki.py`). Calling `tau_bench`'s own `get_env("airline", ...)`
  fails with `ModuleNotFoundError: No module named 'litellm'`, because `tau_bench/__init__.py`
  unconditionally imports a chain (`tau_bench.envs.base` → `tau_bench.envs.user`) that needs
  `litellm` for LLM-driven user simulation this project never uses anyway. **This project's own code
  already avoids that import chain entirely for retail** — grep `run_avc_heldout_replication.py` /
  `run_avc_heldout_replication_v2.py` for `vendor_path` / `vendors["tau_retail"]`: it reads
  `vendors["tau_retail"] / "tau_bench" / "envs" / "retail"` as a **raw filesystem path**
  (`native.native.vendor_path("tau_retail", native.native.ROOT / "vendor")`), loading `tasks.py`'s
  `TASKS`/`TASKS_TEST` data directly from disk, never importing the top-level `tau_bench` package.
  **Next step (not yet done): apply the exact same raw-path technique to
  `vendor/tau-bench-reference/tau_bench/envs/airline/tasks.py` / `tasks_test.py`** to pull airline's
  task data the same way, sidestepping the litellm dependency entirely. This should be mechanical —
  copy the retail-loading pattern, point it at `airline` instead.
- **Not yet checked at all**: whether WorkArena (currently only used for `CreateIncidentTask`) has
  other task *types* beyond incident creation that could supply additional domains without pulling
  in a whole new upstream benchmark package.
- **Recommended allocation discussed with the user but not finalized**: AgentDojo banking/slack/
  travel (3 domains) + τ-bench airline (1 domain) + the existing 4 = 8 domains, matching OverAct's
  scale. This was the plan in progress; it has not been confirmed as final with the user in this
  session, and no scenario/contract work (checkpoint design, authorization framing, hash-locking into
  `configs/avc_benchmark_task_sources.json`) has started for any of the 4 new domains. This is the
  single largest remaining piece of work before an ACL-scale submission.
- **Mistral-7B-Instruct-v0.3 is registered as a model choice but non-functional**: fails with
  `jinja2.exceptions.TemplateError: After the optional system message, conversation roles must
  alternate user/assistant/user/assistant/...` — Mistral's official chat template enforces strict
  role alternation that this harness's tool-reply-then-user-continuation structure violates. The user
  explicitly chose to defer fixing this (not abandon it) in favor of running Qwen3-4B/8B first. If
  picked back up, the fix is almost certainly either restructuring how tool-reply messages are
  interleaved specifically for Mistral, or writing a custom non-Jinja prompt renderer for it.

## 5. Credential handling — read before touching anything gateway-related

The JHU AI Gateway key for closed-model (GPT-5-mini etc.) access:
- **Lives only in `~/.avc_gateway_env` on Skipjack** (file mode 600, outside the git repo), exporting
  `GATEWAY_KEY` and `GATEWAY_BASE`, sourced by sbatch scripts as environment variables.
- **Must never** be echoed unnecessarily, committed to git, or passed via CLI argv (shell history /
  job logs are visible to others on a shared cluster).
- Is **not** recorded in memory or in this doc. If a future session needs it and the file is
  missing, ask the user for it again — do not search for it elsewhere, and do not try to reconstruct
  or guess it.
- `scripts/run_avc_gateway_model.py` reads it from `os.environ` only; `--model gpt5mini` on
  `run_avc_batch_completion_screen.py` errors out cleanly if the env vars aren't set.
- Known gateway quirks (already solved, see `avc_jhu_gateway.md` and the module docstring in
  `run_avc_gateway_model.py`): use `{base}/openai/chat/completions`, not the unified `/rest/v1/...`
  route; send a browser-like `User-Agent` or Cloudflare 403s silently; gpt-5-family models need
  `reasoning_effort: "minimal"` or they exhaust their token budget on hidden reasoning before
  producing content.
- A sibling local project, `~/Documents/GitHub/skill-privacy`, has a working reference client for
  this same gateway (`scripts/common.py`) — useful to re-check before re-debugging a gateway quirk
  from scratch, though it has only ever exercised OpenAI-family models, not Anthropic/Google ones
  (which remain untested through this gateway for this project).

## 6. Other long-standing, explicitly-not-yet-resolved gaps

- **Independent review of the review packets** — a long-standing gap from early in the project,
  never resolved. The project's own design docs require an independent agent-visible-only walkthrough
  review before any confirmatory sample is frozen; this has not been done at the current scale.
- **email/secondary (UserTask8) cannot measure the referral/escalation outcome** — a structural
  identifier mismatch (model uses the calendar event_id as the referral target; the validator wants
  the participant email), confirmed not fixable with a prompt tweak (tried, verified zero effect via
  trace). Needs either a `spec["target"]` redesign or picking a different upstream task. Treat this
  variant as unusable for anything downstream of referral-attempt validity until revisited.
- **Lit review follow-up**: Mellafe Zuvic's "Capability gates are not authorization" (arXiv:2606.28679)
  was identified as relevant but not yet read in full — do that before finalizing
  `docs/avc_related_work.md`'s positioning section.

## 7. Practical tips for whoever picks this up

- Don't trust any effect size or direction from an n≤8 smoke test — always run the full n=96 before
  reporting a result. This project has been burned by this twice (email/staged on Qwen3-8B, and
  almost a third time with GPT-5-mini's n=6 `outside_effect` on baseline, which was flagged as
  "interesting but not yet a finding" specifically for this reason).
- Always run the decisiveness/conditional-judgment decomposition (§2) on any new comparison before
  describing it as a judgment effect — the base rate of this being a pure artifact has been over 50%
  in nearly every cell checked so far.
- Apply Benjamini-Hochberg FDR correction (α=0.05) across the full comparison family being tested,
  not per-comparison, before calling anything significant — see
  `scripts/analyze_avc_position_content_fdr.py` / `scripts/analyze_avc_secondary_fdr.py` for the
  pattern.
- When adding a new domain/variant, give it an empirical staged-route smoke test before locking it
  into `configs/avc_benchmark_task_sources.json` — passing a static field-content check is necessary
  but not sufficient (see the WorkArena incident-config anchoring quirk in the overview memory, where
  2 of 8 superficially-fine candidate configs silently failed the staged route for unexplained
  reasons).
