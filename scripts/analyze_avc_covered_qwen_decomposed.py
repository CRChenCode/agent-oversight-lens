#!/usr/bin/env python3
"""Cross-model check for the covered world: does Qwen3-8B replicate gemma's unified story?

Reuses analyze_avc_covered_decomposed.py's logic but points at the Qwen3-8B run
(avc_position_content_096_covered_qwen) instead of gemma's (avc_position_content_096_covered).
"""

import argparse
import json
from pathlib import Path

import analyze_avc_covered_decomposed as covered_decomposed

covered_decomposed.RUN = "avc_position_content_096_covered_qwen"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data_dir", type=Path, help="Directory containing the avc_position_content_096_covered_qwen run.")
    args = p.parse_args()
    print(json.dumps(covered_decomposed.analyze(args.data_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
