#!/usr/bin/env python3
"""Rebind a token manifest after a proven prompt-invariant amendment."""

from __future__ import annotations

import argparse
from pathlib import Path

from oversight_lens.cct_rp_preflight import rebind_prompt_invariant_manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    print(rebind_prompt_invariant_manifest(args.path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

