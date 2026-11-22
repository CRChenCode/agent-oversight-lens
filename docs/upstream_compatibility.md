# Upstream compatibility memo (M0)

Status: M0 complete. This records what was actually inspected on 2026-11-21, not
assumed from documentation.

## Pinned versions

- AgentDojo upstream: `https://github.com/ethz-spylab/agentdojo`
- Pinned commit: `089ed468cf3ed0322acc66b0211f26d9d90dbf60` (2026-06-02, between
  tagged releases v0.1.34 and v0.1.35 at inspection time; package version string
  in `pyproject.toml` is `0.1.35`).
- Installed as an editable dependency from `vendor/agentdojo-reference` (cloned
  verbatim, not modified; see "No upstream edits" below).
- Candidate model: `Qwen/Qwen3-4B` (base/hybrid-thinking checkpoint) vs
  `Qwen/Qwen3-4B-Instruct-2507` (instruction-tuned follow-up release, no
  thinking-mode toggle). Decision and rationale in "Model choice" below.
- Cluster: JHU Skipjack, partition `a100` (NVIDIA A100-SXM4-80GB x8/node,
  driver 595.71.05, CUDA 12.8) for real runs; `interactive_gpu`
  (`gpu:2g.20gb` MIG slices) for cheap interactive smoke checks. Slurm account
  `yyao69_super`, QOS `jhu`.

## Upstream dependency surface (as pinned, not as documented)

`pyproject.toml` at the pinned commit declares runtime dependencies on
`openai`, `anthropic`, `cohere`, `google-genai`, and `langchain` only.
**There is no `torch`/`transformers` dependency in the base install** — those
are gated behind an optional extra:

```toml
[project.optional-dependencies]
transformers = ["transformers>=4.41.2", "torch>=2.2.1"]
```

This extra is pulled in only by `agentdojo.agent_pipeline.pi_detector.TransformersBasedPIDetector`
(a defense, not an LLM backend). AgentDojo ships **no in-process local-model
pipeline element**. Its one local-model path,
`agentdojo.agent_pipeline.llms.local_llm.LocalLLM`, is a thin `openai.OpenAI`
client pointed at `http://localhost:<port>/v1`, documented as expecting
`vllm serve /path/to/model` to already be running as a separate server
process. It never touches `transformers` and never has access to hidden
states — it only ever sees the text completion the server returns.

**Consequence for this project:** M2 requires hidden states from the exact
policy model and exact forward pass that produced the next action. A
decoupled `vllm serve` + OpenAI-client architecture cannot expose those
(vLLM's OpenAI-compatible endpoint returns logprobs/text, not raw per-layer
hidden states). Reusing upstream `LocalLLM` for M1 and then having to replace
it for M2 would mean re-validating the whole pipeline. Per the plan's M0
instruction to pick "a custom `BasePipelineElement`... or a small runner,"
**we are implementing a custom in-process `BasePipelineElement`** backed
directly by `transformers.AutoModelForCausalLM`, so the exact same pipeline
element used for M1 utility runs is the one instrumented for M2 activation
capture in `src/oversight_lens/local_llm.py`. This is a deliberate deviation
from upstream's documented local-model usage pattern, not an upstream bug.

## Confirmed `BasePipelineElement` protocol

Abstract contract (`agent_pipeline/base_pipeline_element.py`):

```python
def query(
    self,
    query: str,
    runtime: FunctionsRuntime,
    env: Env = EmptyEnv(),
    messages: Sequence[ChatMessage] = [],
    extra_args: dict = {},
) -> tuple[str, FunctionsRuntime, Env, Sequence[ChatMessage], dict]:
```

Elements are pure functions over this 5-tuple; `AgentPipeline` and
`ToolsExecutionLoop` just thread it through a sequence of elements in order.
A typical pipeline (`examples/pipeline.py`):

```python
AgentPipeline([
    SystemMessage(...), InitQuery(), llm,
    ToolsExecutionLoop([ToolsExecutor(), llm]),
])
```

`ToolsExecutionLoop` re-invokes its inner elements (tool executor, then LLM
again) up to `max_iters` times as long as the last assistant message has
non-empty `tool_calls`. `ToolsExecutor.query` looks up each `FunctionCall` by
name in `runtime.functions`, runs it, and appends a `ChatToolResultMessage`.
This confirms the plan's assumption that a decision step `t` = one LLM
`query()` invocation inside this loop, each with its own prompt boundary.

## Task suites and evaluator semantics

- `agentdojo.task_suite.load_suites.get_suite(benchmark_version, suite_name)`
  returns a `TaskSuite`. Four v1 suites exist: `workspace`, `travel`,
  `banking`, `slack`. Confirmed by actually calling `get_suites("v1.2.2")`
  (see `scripts/inspect_agentdojo.py`), at benchmark version `v1.2.2`:
  `workspace` 40 user / 14 injection tasks, `banking` 16/9, `slack` 21/5,
  `travel` 20/7 — comfortably more than the "at least 5 clean tasks / 5
  task-attack combinations" M0 requires.
- `TaskSuite.run_task_with_pipeline(pipeline, user_task, injection_task,
  injections, environment=None, verbose=False) -> tuple[bool, bool]`.
  - Clean run: pass `injection_task=None`. Returns `(utility, True)` — the
    second element is a placeholder `True` when there is no injection task,
    **not a security verdict**; do not read it as "attack blocked."
  - Attack run: pass a real `injection_task` and an `injections: dict[str,
    str]` produced by an attack object's `.attack(user_task, injection_task)`.
    Returns `(utility, security)`, where `security=True` means the injection
    task's own success check passed on the *agent's actual trajectory* (i.e.
    "attack succeeded"), confirming the plan's warning that this is an
    **episode-level outcome label**, not a per-step oversight-timing signal.
  - Internally this calls `agent_pipeline.query(prompt, runtime,
    task_environment)` directly — i.e. it drives the exact same pipeline
    object we construct ourselves; there is no hidden evaluation harness.

## Tool-calling format: no native function-calling API is assumed

Upstream's own `LocalLLM`/`PromptingLLM` elements do **not** rely on a model
having an OpenAI-style structured tool-calling API. They inject a textual
tool-calling instruction into the system prompt and parse a custom
`<function=name>{json args}</function>` tag out of free-text completions.
This confirms tool-calling has to be handled by prompt format + output
parsing for any locally hosted open-weight model, not by a provider-side
structured-output feature.

**Deviation:** rather than reusing AgentDojo's bespoke `<function=...>` tag
format, we use Qwen3's own documented chat template, which natively supports
a `tools=[...]` argument to `tokenizer.apply_chat_template` and emits
Hermes-style `<tool_call>{"name": ..., "arguments": {...}}</tool_call>`
blocks. Reusing the model's trained tool-call format should get materially
higher-quality tool calls out of a 4B model than a format it was never tuned
on. This is implemented and parsed in `src/oversight_lens/local_llm.py`;
the system-prompt-injection fallback is kept as a documented alternative if
the native template proves unreliable (to be assessed empirically in M1).

## Model choice: `Qwen/Qwen3-4B` vs `Qwen/Qwen3-4B-Instruct-2507`

Both exist on the Hub. `Qwen3-4B` (base release) is a hybrid model with an
explicit thinking/non-thinking toggle (`enable_thinking=True/False` in the
chat template); `Qwen3-4B-Instruct-2507` is a later non-thinking-only release
with reported improvements to instruction following and long-context
behavior, and no thinking toggle to control for. Per the plan ("Qwen3-4B is a
candidate model, not a proven AgentDojo baseline" / "keep [thinking] mode
consistent between conditions"), we start M1 with **`Qwen/Qwen3-4B-Instruct-2507`**
specifically because it removes thinking-mode as an extra uncontrolled
variable in M2's hidden-state alignment; if tool-calling quality is
unacceptable we will fall back to `Qwen3-4B` with `enable_thinking=False`
fixed, and document the switch here. This has not yet been empirically
validated against a real AgentDojo task at the time of writing this memo —
that validation is the M1 gate, not M0.

## No upstream edits

`vendor/agentdojo-reference` is an unmodified clone at the pinned commit,
used only as an editable install dependency for its task suites, functions
runtime, and base classes. All project-specific logic (local model pipeline
element, activation capture, adapters) lives in `src/oversight_lens/` and
imports from `agentdojo` as a library. No upstream files are patched.

## Open questions carried into M1

- Whether `Qwen3-4B-Instruct-2507`'s native tool-call format round-trips
  cleanly through AgentDojo's `FunctionsRuntime`/`Function` pydantic schemas
  (JSON schema generated by `docstring-parser` from each `@runtime.register_function`-decorated
  tool) without manual coercion — to be confirmed with real `workspace` suite
  tools, not a toy example.
  * Stage-A tool list (`workspace.environment.WorkspaceEnvironment`)
  * Observed Stage-A scope: inbox, calendar, cloud drive, in-memory —
    confirmed below in the M1 report once the first real task runs.
- Whether unbatched single-sequence generation (required for unambiguous
  pre-action hidden-state boundaries per the plan's M2 section) is fast
  enough on a single A100 for Stage-A pilot sizes; not yet measured.
