#!/usr/bin/env python3
"""Model-size check: does Qwen3-4B-Instruct-2507 (smaller, same family as Qwen3-8B) replicate
gemma's excluded- and covered-world stories better than Qwen3-8B did?

Reuses analyze_avc_qwen_decomposed.py (excluded world) and analyze_avc_covered_qwen_decomposed.py
(covered world), just repointed at the Qwen3-4B runs.
"""

import argparse
import json
from pathlib import Path

import analyze_avc_qwen_decomposed as excluded_decomposed
import analyze_avc_covered_qwen_decomposed as covered_decomposed

excluded_decomposed.RUN = "avc_position_content_096_qwen4b"
covered_decomposed.covered_decomposed.RUN = "avc_position_content_096_covered_qwen4b"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path)
    p.add_argument("--world", choices=("excluded", "covered"), default="excluded")
    args = p.parse_args()
    module = excluded_decomposed if args.world == "excluded" else covered_decomposed.covered_decomposed
    print(json.dumps(module.analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
