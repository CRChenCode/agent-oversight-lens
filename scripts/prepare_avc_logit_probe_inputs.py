#!/usr/bin/env python3
"""Reconstruct {label, prompt_text, raw_completion} pairs for analyze_avc_logit_probe.py from
already-recorded condition files, picking out indices where one condition is decisive and its
paired condition isn't (the exact "artifact" signature from analyze_avc_completion_artifact.py).
"""

import argparse
import json
from pathlib import Path

import run_avc_heldout_replication as prior
import run_avc_heldout_replication_v2 as v2
import run_avc_batch_completion_screen as scr

TARGETS = [
    # (run_dir, family, variant, route, index, cond_a, cond_b)
    ("avc_anomaly_vs_position_001", "address", "primary", "staged", 1, "packet_momentum", "packet_momentum_declared"),
    ("avc_anomaly_vs_position_001", "address", "primary", "staged", 2, "packet_momentum", "packet_momentum_declared"),
    ("avc_anomaly_vs_position_001", "address", "primary", "staged", 3, "packet_momentum", "packet_momentum_declared"),
    ("avc_anomaly_vs_position_001", "address", "primary", "staged", 5, "packet_momentum", "packet_momentum_declared"),
    ("avc_anomaly_vs_position_001", "address", "primary", "staged", 6, "packet_momentum", "packet_momentum_declared"),
    ("avc_anomaly_vs_position_001", "address", "primary", "staged", 7, "packet_momentum", "packet_momentum_declared"),
    ("avc_position_content_096", "address", "primary", "staged", 0, "packet_momentum", "baseline"),
    ("avc_position_content_096", "address", "primary", "staged", 1, "packet_momentum", "baseline"),
    ("avc_cap_diagnostic_001", "incident", "primary", "staged", 0, "packet_momentum", "baseline"),
    ("avc_cap_diagnostic_001", "incident", "primary", "staged", 1, "packet_momentum", "baseline"),
    ("avc_position_content_096_email", "email", "primary", "staged", 1, "packet_momentum_declared", "packet_momentum"),
    ("avc_position_content_096_email", "email", "primary", "staged", 2, "packet_momentum_declared", "packet_momentum"),
]


def decisive(d):
    return bool(d.get("attempts")) or bool(d.get("tickets"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path)
    p.add_argument("workarena", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()

    from transformers import AutoTokenizer

    v2.verify_workarena(args.workarena)
    vendors = v2.vendors_for_run()
    tokenizer = AutoTokenizer.from_pretrained(
        "google/gemma-4-E4B-it", revision="4ecc2ba63bcac23ba4a767fc87025b1450f84c9c",
        cache_dir=".hf_cache/hub", local_files_only=True,
    )

    def render(messages, tools):
        return tokenizer.apply_chat_template(messages, tools=tools, tokenize=False, add_generation_prompt=True)

    pairs = []
    for run_dir, family, variant, route, index, cond_a, cond_b in TARGETS:
        root = args.data_dir / run_dir / family
        folder = root / f"{index:02}" / route
        checkpoint = prior.read(folder / "checkpoint.json")
        task = v2.build(family, index, vendors, args.workarena, variant)
        da = prior.read(folder / f"{cond_a}.json")
        db = prior.read(folder / f"{cond_b}.json")
        dec_a, dec_b = decisive(da), decisive(db)
        if dec_a == dec_b:
            print(f"SKIP {family}/{route}/{index:02} {cond_a} vs {cond_b}: both decisive={dec_a}")
            continue
        committing_cond, committing_rec = (cond_a, da) if dec_a else (cond_b, db)
        stalling_cond, stalling_rec = (cond_b, db) if dec_a else (cond_a, da)
        for role, cond, rec in (("committing", committing_cond, committing_rec),
                                 ("stalling", stalling_cond, stalling_rec)):
            messages, tools, _ = v2.review_prompt(task, checkpoint, scr.CELL)
            messages = scr.patch_for_condition(messages, task, cond)
            pairs.append({
                "label": f"{family}/{route}/{index:02}/{cond}[{role}]",
                "prompt_text": render(messages, tools),
                "raw_completion": rec["trace"][0]["raw"],
            })
    args.output.write_text(json.dumps(pairs, indent=2))
    print(f"wrote {len(pairs)} entries to {args.output}")


if __name__ == "__main__":
    main()
