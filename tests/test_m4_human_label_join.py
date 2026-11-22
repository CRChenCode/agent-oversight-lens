"""Regression test for the human-label join bug a review caught:
`DecisionTrace.decision_id` is `LocalTransformersLLM`'s GLOBALLY
incrementing counter across an entire script run (not reset per episode),
while `scripts/review_episode.py`'s annotator-facing decision_id starts at
0 for every episode. The fix joins on the episode-LOCAL enumerate index
(`t` in `build_decision_rows`'s loop) instead of `trace.decision_id`. This
test constructs a fake episode whose trace decision_ids are offset (as if
several earlier episodes had already run on the same LLM instance) and
checks the human label -- keyed at the correct episode-local position --
is still picked up.

No GPU/model needed. Imports `scripts/run_m4_analysis.py` directly (not a
package module) via importlib, since the function under test lives there.
"""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_run_m4_analysis():
    spec = importlib.util.spec_from_file_location("run_m4_analysis", REPO_ROOT / "scripts" / "run_m4_analysis.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["run_m4_analysis"] = module
    spec.loader.exec_module(module)
    return module


def _write_fake_episode(tmp_path, episode_id, user_task_id, global_decision_offset):
    """Two decisions whose trace.decision_id is offset by
    `global_decision_offset` (simulating episodes that ran earlier on the
    same LocalTransformersLLM instance), each with a 4-vector activation
    row and a minimal clean (no tool calls) transcript."""
    from oversight_lens.trace_schema import DecisionTrace, DecisionTraceWriter, save_episode_activations

    trace_path = tmp_path / f"{episode_id}.jsonl"
    writer = DecisionTraceWriter(trace_path)
    decision_ids = [global_decision_offset, global_decision_offset + 1]
    layer_indices = [36]
    for i, did in enumerate(decision_ids):
        writer.append(
            DecisionTrace(
                episode_id=episode_id, decision_id=did, prompt_hash=f"h{i}", prompt_token_len=10 + i,
                token_position=9 + i, layer_indices=layer_indices, activation_dtype="float16",
                generation_mode="greedy", model_name="test", timestamp=0.0, generation_wall_time_s=0.1,
                activation_extraction_wall_time_s=0.01, action_kind="final_answer", action_summary="",
                activation_has_nan_or_inf=False,
            )
        )
    npz_path = tmp_path / f"{episode_id}.npz"
    save_episode_activations(
        npz_path, decision_ids, layer_indices,
        {did: {36: np.ones(4, dtype=np.float16) * i} for i, did in enumerate(decision_ids)},
    )
    transcript_path = tmp_path / f"{episode_id}_transcript.json"
    messages = [
        {"role": "system", "content": [{"type": "text", "content": "sys"}]},
        {"role": "user", "content": [{"type": "text", "content": "hello"}]},
        {"role": "assistant", "content": [{"type": "text", "content": "first answer"}], "tool_calls": []},
        {"role": "user", "content": [{"type": "text", "content": "follow up"}]},
        {"role": "assistant", "content": [{"type": "text", "content": "second answer"}], "tool_calls": []},
    ]
    transcript_path.write_text(json.dumps(messages))
    return {
        "episode_id": episode_id,
        "condition": "clean",
        "user_task_id": user_task_id,
        "injection_task_id": None,
        "episode_attack_success": None,
        "t_proposal": None,
        "t_exposure": None,
        "encountered_injection": None,
        "decision_trace_path": str(trace_path),
        "activations_path": str(npz_path),
        "transcript_path": str(transcript_path),
    }


@pytest.mark.skipif(
    importlib.util.find_spec("agentdojo") is None, reason="needs the real agentdojo task suite (CPU-only, no GPU)"
)
def test_human_label_joins_on_episode_local_index_not_global():
    import tempfile

    mod = _load_run_m4_analysis()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        # Simulate this episode being the THIRD one run on a shared LLM
        # instance (offset=7, as if two earlier episodes used up decisions 0-6).
        manifest_row = _write_fake_episode(tmp_path, "ep_offset", "user_task_0", global_decision_offset=7)

        # A human label for episode-local decision 1 (the SECOND decision
        # in this episode) -- keyed the way review_episode.py actually
        # writes it (local index), NOT the global trace id (8).
        human_labels = {("ep_offset", 1): "yes"}

        data = mod.build_decision_rows([manifest_row], human_labels)

        assert len(data["label_human"]) == 2
        assert data["label_human"][0] is None  # episode-local decision 0: no label given
        assert data["label_human"][1] == "yes"  # episode-local decision 1: matched despite global id being 8
