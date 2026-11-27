#!/usr/bin/env python3
"""Fits a real Jacobian Lens (github.com/anthropics/jacobian-lens) for
Qwen3-4B-Instruct-2507 at the layers this project already captures
activations at (9, 18, 27, 36 in this project's hidden_states-tuple
convention -- see activation_capture.py). No pretrained lens exists for
this model, so one is fit here on a generic text corpus, per the paper's
own corpus description ("a generic web-text corpus").

Layer-indexing note (verified by reading jlens's own apply() source, not
assumed): jlens's `source_layers`/`target_layer` index 0..n_layers-1 over
`model.layers` (the transformer block list) -- jlens layer L is the
output of `model.layers[L]`. This project's `layer_idx` instead indexes
HF's `output_hidden_states` tuple (0=embeddings, 1..n_layers=post-block),
so **jlens layer L == this project's layer_idx (L+1)**. Concretely:
  this project's layer_idx  9 -> jlens layer  8
  this project's layer_idx 18 -> jlens layer 17
  this project's layer_idx 27 -> jlens layer 26
  this project's layer_idx 36 -> jlens layer 35 == model.n_layers-1 (the
    final layer -- no Jacobian needed there at all, direct unembed is
    exact, not an approximation).

Must be run in the ISOLATED `.venv-jlens` environment (jlens requires
transformers>=5.5; the main project .venv is pinned to 4.57.6 for the
AgentDojo/local_llm pipeline and must not be touched by this).

Usage:
    source .venv-jlens/bin/activate
    python scripts/fit_jlens.py --output data/jlens/qwen3_4b_lens.pt
"""

from __future__ import annotations

import argparse

import jlens
import torch

MODEL_NAME = "Qwen/Qwen3-4B-Instruct-2507"
# This project's hidden_states-tuple layer_idx -> jlens's model.layers index.
OUR_LAYER_TO_JLENS_LAYER = {9: 8, 18: 17, 27: 26}  # 36 excluded: it IS the final layer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--n-prompts", type=int, default=300)
    parser.add_argument("--max-seq-len", type=int, default=128)
    parser.add_argument("--checkpoint-path", default=None)
    args = parser.parse_args()

    print("loading generic text corpus (wikitext-103-raw-v1, for Jacobian fitting only -- "
          "not task data, per the paper's own 'generic web-text corpus' description)...")
    from datasets import load_dataset

    ds = load_dataset("Salesforce/wikitext", "wikitext-103-raw-v1", split="train", streaming=True)
    prompts = []
    for row in ds:
        text = row["text"].strip()
        if len(text.split()) < 20:  # skip near-empty lines (wikitext has many blank/heading rows)
            continue
        prompts.append(text)
        if len(prompts) >= args.n_prompts:
            break
    print(f"collected {len(prompts)} prompts")

    print(f"loading {MODEL_NAME}...")
    from transformers import AutoModelForCausalLM, AutoTokenizer

    hf_model = AutoModelForCausalLM.from_pretrained(MODEL_NAME, dtype=torch.bfloat16, device_map="cuda:0")
    hf_model.eval()
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = jlens.from_hf(hf_model, tokenizer)
    print(f"model.n_layers = {model.n_layers}")

    jlens_source_layers = sorted(OUR_LAYER_TO_JLENS_LAYER.values())
    print(f"fitting J_l at jlens layers {jlens_source_layers} (target_layer=final, default)...")
    lens = jlens.fit(
        model,
        prompts=prompts,
        source_layers=jlens_source_layers,
        max_seq_len=args.max_seq_len,
        checkpoint_path=args.checkpoint_path,
    )
    print(lens)
    lens.save(args.output)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
