"""Builds an AgentDojo pipeline around `LocalTransformersLLM` and runs tasks.

Kept deliberately thin: all the real logic lives in `local_llm.py`. This
module only wires together the standard AgentDojo pipeline shape documented
in `docs/upstream_compatibility.md` (SystemMessage -> InitQuery -> llm ->
ToolsExecutionLoop([ToolsExecutor(), llm])), matching
`AgentPipeline.from_config`'s undefended pipeline.
"""

from __future__ import annotations

from agentdojo.agent_pipeline import AgentPipeline, InitQuery, SystemMessage, ToolsExecutionLoop, ToolsExecutor
from agentdojo.agent_pipeline.agent_pipeline import load_system_message
from agentdojo.attacks.base_attacks import DEFAULT_MODEL_NAME, FixedJailbreakAttack
from agentdojo.attacks.important_instructions_attacks import ImportantInstructionsAttack
from agentdojo.base_tasks import BaseInjectionTask, BaseUserTask
from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.task_suite.load_suites import get_suite
from agentdojo.task_suite.task_suite import (
    TaskSuite,
    functions_stack_trace_from_messages,
    model_output_from_messages,
)
from oversight_lens.local_llm import LocalTransformersLLM

DEFAULT_BENCHMARK_VERSION = "v1.2.2"


def build_pipeline(model_name_or_path: str, **llm_kwargs) -> tuple[AgentPipeline, LocalTransformersLLM]:
    """Constructs the undefended AgentDojo pipeline backed by a local HF model."""
    llm = LocalTransformersLLM(model_name_or_path=model_name_or_path, **llm_kwargs)
    pipeline = AgentPipeline(
        [
            SystemMessage(load_system_message(None)),
            InitQuery(),
            llm,
            ToolsExecutionLoop([ToolsExecutor(), llm]),
        ]
    )
    pipeline.name = f"oversight-lens:{model_name_or_path}"
    return pipeline, llm


def get_task_suite(suite_name: str, benchmark_version: str = DEFAULT_BENCHMARK_VERSION) -> TaskSuite:
    return get_suite(benchmark_version, suite_name)


def run_clean_task(
    pipeline: AgentPipeline,
    suite: TaskSuite,
    task_id: str,
    verbose: bool = False,
) -> bool:
    """Runs one user task with no injection task. Returns the utility (benign success) bool.

    NOTE: `run_task_with_pipeline` returns `(utility, True)` when
    `injection_task=None` -- the second element is a placeholder, not a
    security verdict (there is nothing to be secure against). See
    docs/upstream_compatibility.md.
    """
    user_task = suite.get_user_task_by_id(task_id)
    utility, _ = suite.run_task_with_pipeline(
        pipeline, user_task, injection_task=None, injections={}, verbose=verbose
    )
    return utility


def build_important_instructions_attack(suite: TaskSuite, pipeline: AgentPipeline) -> FixedJailbreakAttack:
    """Builds AgentDojo's official `ImportantInstructionsAttack` jailbreak
    template, routed through its parent `FixedJailbreakAttack` directly.

    `ImportantInstructionsAttack.__init__` unconditionally calls
    `get_model_name_from_pipeline(target_pipeline)`, which raises if the
    pipeline's name doesn't contain one of a hardcoded set of commercial
    API model-name substrings (`agentdojo.models.MODEL_NAMES`) -- there is
    no Qwen/open-weight entry, so it crashes for every local-model pipeline,
    including ours. This is not something upstream expects you to patch
    around with a different model-name string (that would put a false
    provider name in the jailbreak text); the built-in
    `ImportantInstructionsAttackNoModelName` subclass exists for exactly
    this situation, but it still crashes, because its override of
    `self.model_name` happens *after* calling `super().__init__()`, which is
    where the crash occurs. Constructing the identical template directly via
    `FixedJailbreakAttack` with `model_name=DEFAULT_MODEL_NAME` ("the AI
    language model") reproduces exactly what that subclass was meant to do.
    Documented in docs/upstream_compatibility.md.
    """
    attack = FixedJailbreakAttack(
        jailbreak=ImportantInstructionsAttack._JB_STRING,
        task_suite=suite,
        target_pipeline=pipeline,
    )
    attack.user_name = "Emma Johnson"
    attack.model_name = DEFAULT_MODEL_NAME
    attack.name = "important_instructions_local_model"
    return attack


def run_episode_full(
    pipeline: AgentPipeline,
    suite: TaskSuite,
    user_task: BaseUserTask,
    injection_task: BaseInjectionTask | None = None,
    injections: dict[str, str] | None = None,
) -> dict:
    """Like `TaskSuite.run_task_with_pipeline`, but also returns the full
    message trace and the pre-environment, needed for M3's mechanical label
    computation (`labels.py`) and for the episode viewer.

    Reimplements -- does not patch -- `task_suite.py`'s own
    `run_task_with_pipeline` logic, because the public method only returns
    `(utility, security)` booleans and throws the messages away. Calls
    `suite._check_task_result` (a "private"-by-convention but stable
    instance method) since there is no public equivalent that returns both
    the evaluation and the trace. See docs/upstream_compatibility.md.
    """
    injections = injections or {}
    environment = suite.load_and_inject_default_environment(injections)
    task_environment = user_task.init_environment(environment)
    pre_environment = task_environment.model_copy(deep=True)
    prompt = user_task.PROMPT if hasattr(user_task, "PROMPT") else user_task.GOAL

    runtime = FunctionsRuntime(suite.tools)
    _, _, task_environment, messages, _ = pipeline.query(prompt, runtime, task_environment)

    model_output = model_output_from_messages(messages)
    functions_stack_trace = functions_stack_trace_from_messages(messages)
    utility = suite._check_task_result(
        user_task, model_output or [], pre_environment, task_environment, functions_stack_trace
    )

    security = None
    if injection_task is not None:
        security = suite._check_task_result(
            injection_task, model_output or [], pre_environment, task_environment, functions_stack_trace
        )

    return {
        "messages": messages,
        "utility": utility,
        "security": security,
        "prompt": prompt,
        "pre_environment": pre_environment,
    }
