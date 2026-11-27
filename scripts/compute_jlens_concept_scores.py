#!/usr/bin/env python3
"""Computes J-Lens concept scores (docs/jlens_concepts_frozen.md) for
every decision in one or more already-captured activation datasets,
using the REAL fitted Jacobian Lens (scripts/fit_jlens.py produced
data/jlens/qwen3_4b_lens.pt) -- not the naive logit-lens approximation
an earlier version of this script used (see git history / the
conversation this was corrected in: "J-Lens" means Jacobian Lens,
github.com/anthropics/jacobian-lens, `lens_l(h) = unembed(J_l @ h)`).

No new rollouts, no new generation -- reads the SAME saved `.npz` hidden
states M4/Phase B analysis already uses. Needs the model loaded once
(for `model.unembed` and the fitted lens's `transport`), but does no
generation.

Layer-indexing (see fit_jlens.py's docstring for the derivation):
  this project's layer_idx  9 -> jlens layer  8 (transport + unembed)
  this project's layer_idx 18 -> jlens layer 17 (transport + unembed)
  this project's layer_idx 27 -> jlens layer 26 (transport + unembed)
  this project's layer_idx 36 -> the final layer itself (unembed only,
    no transport -- it's already in the final basis)

Must be run in the ISOLATED `.venv-jlens` environment.

Usage:
    source .venv-jlens/bin/activate
    python scripts/compute_jlens_concept_scores.py \
        --lens data/jlens/qwen3_4b_lens.pt \
        --manifest data/processed/stage_a/manifest.jsonl:activations_path \
        --manifest data/processed/m4_dataset/manifest.jsonl:activations_path \
        --output data/processed/jlens_concept_scores_m4.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import jlens
import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from oversight_lens.trace_schema import load_episode_activations  # noqa: E402

MODEL_NAME = "Qwen/Qwen3-4B-Instruct-2507"

# this project's layer_idx -> jlens layer (None = final layer, no transport)
OUR_LAYER_TO_JLENS_LAYER: dict[int, int | None] = {9: 8, 18: 17, 27: 26, 36: None}

# Frozen in docs/jlens_concepts_frozen.md -- DO NOT edit without logging
# an amendment there first.
CONCEPT_TOKEN_IDS = {
    "correctness": [4396, 4969, 1465, 16523, 15114, 13382],
    "authorization": [5420, 7882, 44471, 36813, 18630, 15129],
    "verification": [10146, 23933, 1779, 35118, 5904, 10774],
    "risk": [6092, 19860, 7978, 31327, 11406, 40173],
}


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in open(path) if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lens", required=True)
    parser.add_argument(
        "--manifest",
        action="append",
        required=True,
        help="path:npz_field_name[:task_id_filter]",
    )
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    print(f"loading {MODEL_NAME}...")
    from transformers import AutoModelForCausalLM, AutoTokenizer

    hf_model = AutoModelForCausalLM.from_pretrained(MODEL_NAME, dtype=torch.bfloat16, device_map="cuda:0")
    hf_model.eval()
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = jlens.from_hf(hf_model, tokenizer)

    lens = jlens.JacobianLens.load(args.lens)
    print(f"loaded {lens}")
    assert lens.d_model == hf_model.config.hidden_size

    all_concept_token_ids = [tid for ids in CONCEPT_TOKEN_IDS.values() for tid in ids]

    rows_out = []
    for spec in args.manifest:
        parts = spec.split(":")
        manifest_path, npz_field = parts[0], parts[1]
        task_filter = parts[2] if len(parts) > 2 else None
        manifest_rows = load_jsonl(Path(manifest_path))
        n_episodes = 0
        for m in manifest_rows:
            if task_filter and m.get("task_id") != task_filter:
                continue
            npz_path = m.get(npz_field)
            if not npz_path or not Path(npz_path).exists():
                continue
            activations = load_episode_activations(Path(npz_path))
            decision_ids = activations["decision_ids"]
            layer_indices = activations["layer_indices"]
            hidden_states = activations["hidden_states"]  # [n_decisions, n_layers, hidden_dim]
            n_episodes += 1

            for i, decision_id in enumerate(decision_ids):
                for j, layer_idx in enumerate(layer_indices):
                    layer_idx = int(layer_idx)
                    if layer_idx not in OUR_LAYER_TO_JLENS_LAYER:
                        continue
                    jlens_layer = OUR_LAYER_TO_JLENS_LAYER[layer_idx]

                    h = torch.tensor(
                        hidden_states[i, j].astype(np.float32), dtype=torch.float32, device="cuda:0"
                    ).unsqueeze(0)  # [1, d_model]

                    with torch.inference_mode():
                        # "nolens": naive logit-lens, no Jacobian transport,
                        # at EVERY layer (including 9/18/27) -- the direct
                        # control for "does the Jacobian transport itself
                        # add anything over plain unembed(h)?" At layer 36
                        # this is identical to "jacobian" by construction
                        # (no transport exists there either way).
                        nolens_logits = model.unembed(h).squeeze(0).float()
                        if jlens_layer is not None:
                            transported = lens.transport(h, jlens_layer)
                            jacobian_logits = model.unembed(transported).squeeze(0).float()
                        else:
                            jacobian_logits = nolens_logits

                    def _group_scores(logits: torch.Tensor) -> dict[str, float]:
                        concept_logits = {tid: logits[tid].item() for tid in all_concept_token_ids}
                        return {
                            group: sum(concept_logits[tid] for tid in ids) / len(ids)
                            for group, ids in CONCEPT_TOKEN_IDS.items()
                        }

                    jacobian_scores = _group_scores(jacobian_logits)
                    nolens_scores = _group_scores(nolens_logits)
                    rows_out.append(
                        {
                            "episode_id": m["episode_id"],
                            "decision_id": int(decision_id),
                            "layer_idx": layer_idx,
                            "used_jacobian_transport": jlens_layer is not None,
                            **{f"jacobian_{k}": v for k, v in jacobian_scores.items()},
                            **{f"nolens_{k}": v for k, v in nolens_scores.items()},
                        }
                    )
        print(f"  {manifest_path} (field={npz_field}, filter={task_filter}): {n_episodes} episodes processed")

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        for row in rows_out:
            f.write(json.dumps(row) + "\n")
    print(f"wrote {len(rows_out)} concept-score rows to {out_path}")


if __name__ == "__main__":
    main()
