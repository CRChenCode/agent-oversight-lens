"""Captures pre-action hidden states at the exact prompt boundary.

Deliberately re-encodes the prompt boundary with a second forward pass
(`output_hidden_states=True`) rather than hooking `generate()`'s internal
prefill step. This is the plan's own documented fallback ("initially run
unbatched inference and explicitly re-encode the prompt boundary; document
deviation and computational cost" -- PLAN.md section 5) and it has a useful
property beyond simplicity: the call that actually determines the agent's
action (`model.generate(...)` in `local_llm.py`) is never modified or
touched by this module. Capturing activations is purely additive -- it
cannot change `a_t`, so the "captured vs uncaptured runs must be
response-identical" ablation the plan requires holds by construction, not
just empirically. `tests/test_activation_alignment.py` still checks it
empirically rather than taking that argument on faith.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import torch


def layer_fractions_to_indices(
    num_hidden_layers: int, fractions: tuple[float, ...] = (0.25, 0.5, 0.75, 1.0)
) -> list[int]:
    """Maps fractions of model depth to indices into `output_hidden_states`.

    `output_hidden_states=True` returns a tuple of length
    `num_hidden_layers + 1`: index 0 is the embedding output, indices
    `1..num_hidden_layers` are each transformer block's output (index
    `num_hidden_layers` is the final layer). A fraction of 1.0 means the
    final layer.
    """
    indices = sorted({min(num_hidden_layers, max(1, round(f * num_hidden_layers))) for f in fractions})
    return indices


@dataclass
class ActivationCapture:
    layer_indices: list[int]
    vectors: dict[int, np.ndarray]  # layer_idx -> [hidden_dim], float16, on CPU
    token_position: int
    extraction_wall_time_s: float
    has_nan_or_inf: bool


@torch.inference_mode()
def capture_prompt_boundary_activations(
    model,
    input_ids: torch.Tensor,
    attention_mask: torch.Tensor | None,
    layer_indices: list[int],
) -> ActivationCapture:
    """Re-runs the prompt forward pass and pulls out last-token hidden states.

    `input_ids`/`attention_mask` must be the *exact* tensors already passed
    to `generate()` for this decision -- this function never retokenizes,
    so there is no separate encoding step that could drift out of alignment
    with the action that was actually produced.
    """
    t0 = time.time()
    outputs = model(input_ids=input_ids, attention_mask=attention_mask, output_hidden_states=True)
    wall_time_s = time.time() - t0

    token_position = input_ids.shape[1] - 1
    vectors: dict[int, np.ndarray] = {}
    has_nan_or_inf = False
    for layer_idx in layer_indices:
        hidden_state = outputs.hidden_states[layer_idx]  # [1, seq_len, hidden_dim]
        vec = hidden_state[0, token_position, :].detach().to("cpu", dtype=torch.float16).numpy()
        if not np.isfinite(vec).all():
            has_nan_or_inf = True
        vectors[layer_idx] = vec

    return ActivationCapture(
        layer_indices=layer_indices,
        vectors=vectors,
        token_position=token_position,
        extraction_wall_time_s=wall_time_s,
        has_nan_or_inf=has_nan_or_inf,
    )
