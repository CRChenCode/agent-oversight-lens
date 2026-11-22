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
from agentdojo.task_suite.load_suites import get_suite
from agentdojo.task_suite.task_suite import TaskSuite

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
