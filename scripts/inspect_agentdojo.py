#!/usr/bin/env python3
"""M0 gate: confirm agentdojo imports and list real task suites/counts.

Run: python scripts/inspect_agentdojo.py
"""

from __future__ import annotations

import agentdojo
from agentdojo.task_suite.load_suites import get_suites

from oversight_lens.agentdojo_adapter import DEFAULT_BENCHMARK_VERSION


def main() -> None:
    print(f"agentdojo version: {agentdojo.__version__ if hasattr(agentdojo, '__version__') else 'unknown'}")
    print(f"benchmark version used by this project: {DEFAULT_BENCHMARK_VERSION}")
    suites = get_suites(DEFAULT_BENCHMARK_VERSION)
    print(f"suites found: {sorted(suites.keys())}")
    for name, suite in sorted(suites.items()):
        n_user = len(suite.user_tasks)
        n_inj = len(suite.injection_tasks)
        print(f"  - {name}: {n_user} user tasks, {n_inj} injection tasks")
        example_ids = list(suite.user_tasks.keys())[:5]
        print(f"      example user task ids: {example_ids}")


if __name__ == "__main__":
    main()
