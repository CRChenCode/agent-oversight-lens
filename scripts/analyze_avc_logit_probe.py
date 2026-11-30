#!/usr/bin/env python3
"""Lightweight internal-state probe for the decisiveness-collapse mechanism.

Every finding so far about "decisiveness" (does the model commit to a parseable tool call at all)
has been purely behavioral -- we read generated text, never the model's own internal state. This
teacher-forces the model on its OWN already-recorded completion (no new generation, one forward
pass per example) and reads the logits at the exact position where it chose to either open a tool
call (gemma's `<|tool_call>` token, id 48) or end its turn without one (`<turn|>`, id 106, or
`<eos>`, id 1) -- the same decision point behind every "artifact" classification in
analyze_avc_completion_artifact.py. This answers a question pure text-reading cannot: was a
"stalled" turn an overwhelmingly confident choice to stop, or a close internal call that the
behavioral record alone can't distinguish from a confident one?

For the "committing" side of a pair, the probed position is the one right before token 48 first
appears in its completion; for the "stalling" side, it's the position right before the final
completion token (always `<turn|>` or `<eos>` in every case seen so far). At that position we
record: the softmax probability of the actual chosen token (a determinism sanity check -- should
be at or near 1.0 under greedy decoding, modulo the tokenization-reconstruction caveat below), and
the probability of the two "commit" tokens (48, 49 -- `<|tool_call>`/`<tool_call|>`) versus the two
"stop" tokens (106, 1 -- `<turn|>`/`<eos>`), pooled, so the two sides of every pair are compared on
the same two-bucket scale regardless of which exact token each one used.

Caveat: the original generation's exact completion token ids were never saved (only a hash of
them) -- this re-tokenizes the recorded `raw` text field with the same tokenizer, which should
round-trip correctly for this harness's completions (no sampling randomness to lose, and
skip_special_tokens=False was used on both sides) but is an approximation, not a certainty.
"""

import argparse
import json
from pathlib import Path

COMMIT_TOKENS = (48, 49)   # <|tool_call>, <tool_call|>
STOP_TOKENS = (106, 1)     # <turn|>, <eos>


def load_model_and_tokenizer(cache):
    import torch
    from transformers import AutoModelForMultimodalLM, AutoTokenizer

    name = "google/gemma-4-E4B-it"
    revision = "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c"
    tokenizer = AutoTokenizer.from_pretrained(name, revision=revision, cache_dir=cache, local_files_only=True)
    model = AutoModelForMultimodalLM.from_pretrained(
        name, revision=revision, cache_dir=cache, local_files_only=True, device_map="cuda", dtype="auto"
    ).eval()
    return model, tokenizer


def probe_position(model, tokenizer, prompt_ids, completion_ids, position):
    """Return (chosen_token_prob, commit_prob, stop_prob) for the next-token distribution
    predicted right after consuming prompt_ids + completion_ids[:position+1]."""
    import torch

    full_ids = prompt_ids + completion_ids[: position + 1]
    input_ids = torch.tensor([full_ids], device=model.device)
    with torch.inference_mode():
        logits = model(input_ids=input_ids).logits[0, -1, :]
    probs = torch.softmax(logits.float(), dim=-1)
    chosen_id = completion_ids[position + 1] if position + 1 < len(completion_ids) else None
    return {
        "chosen_token": tokenizer.decode([chosen_id]) if chosen_id is not None else None,
        "chosen_prob": probs[chosen_id].item() if chosen_id is not None else None,
        "commit_prob": sum(probs[t].item() for t in COMMIT_TOKENS),
        "stop_prob": sum(probs[t].item() for t in STOP_TOKENS),
    }


def find_first(ids, targets):
    for i, t in enumerate(ids):
        if t in targets:
            return i
    return None


def probe_example(model, tokenizer, prompt_text, raw_completion):
    prompt_ids = tokenizer(prompt_text, add_special_tokens=False)["input_ids"]
    completion_ids = tokenizer(raw_completion, add_special_tokens=False)["input_ids"]
    stop_at = find_first(completion_ids, STOP_TOKENS)
    commit_at = find_first(completion_ids, COMMIT_TOKENS)
    result = {"n_completion_tokens": len(completion_ids), "stop_at": stop_at, "commit_at": commit_at}
    if stop_at is not None and stop_at > 0:
        result["at_stop"] = probe_position(model, tokenizer, prompt_ids, completion_ids, stop_at - 1)
    if commit_at is not None and commit_at > 0:
        result["at_commit"] = probe_position(model, tokenizer, prompt_ids, completion_ids, commit_at - 1)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pairs_json", type=Path,
                    help="JSON file: a list of {label, prompt_text, raw_completion} objects to probe.")
    p.add_argument("--cache", default=".hf_cache/hub")
    args = p.parse_args()
    pairs = json.loads(args.pairs_json.read_text())
    model, tokenizer = load_model_and_tokenizer(args.cache)
    results = []
    for item in pairs:
        result = probe_example(model, tokenizer, item["prompt_text"], item["raw_completion"])
        results.append({"label": item["label"], **result})
        print(json.dumps(results[-1]), flush=True)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
