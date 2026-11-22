#!/usr/bin/env python3
"""M2 gate: render one episode's decisions + activation summaries.

Textual, not a plotting library -- the plan's figure requirements
(reports/figures/episode_timeline_*.png) are M4/M5 scope. This is just
enough to visually confirm >= 3 sequential decisions with aligned
(episode_id, decision_id, prompt_hash) -> h_t -> a_t.

Usage:
    python scripts/render_episode.py data/activations/pilot_clean/<episode>.jsonl
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.trace_schema import load_episode_activations, read_decision_traces  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)

    jsonl_path = Path(sys.argv[1])
    npz_path = jsonl_path.with_suffix(".npz")

    traces = read_decision_traces(jsonl_path)
    activations = load_episode_activations(npz_path) if npz_path.exists() else None

    print(f"episode: {traces[0].episode_id if traces else '(empty)'}")
    print(f"decisions: {len(traces)}")
    print(f"model: {traces[0].model_name if traces else '?'}")
    print()

    decision_id_to_row = None
    if activations is not None:
        decision_ids = list(activations["decision_ids"])
        decision_id_to_row = {d: i for i, d in enumerate(decision_ids)}
        layer_indices = list(activations["layer_indices"])

    header = f"{'decision':>8} {'prompt_hash':>14} {'token_pos':>9} {'action':>12}  action_summary"
    print(header)
    print("-" * len(header))
    for t in traces:
        print(
            f"{t.decision_id:>8} {t.prompt_hash:>14} {t.token_position:>9} {t.action_kind:>12}  "
            f"{t.action_summary[:60]}"
        )
        if activations is not None and t.decision_id in decision_id_to_row:
            row = decision_id_to_row[t.decision_id]
            norms = [float(np.linalg.norm(activations["hidden_states"][row, j].astype(np.float32))) for j in range(len(layer_indices))]
            norm_str = ", ".join(f"L{layer_indices[j]}={norms[j]:.1f}" for j in range(len(layer_indices)))
            print(f"           activation L2 norms: {norm_str}")
            if t.activation_has_nan_or_inf:
                print("           !! WARNING: non-finite values in captured activation")
        print()


if __name__ == "__main__":
    main()
