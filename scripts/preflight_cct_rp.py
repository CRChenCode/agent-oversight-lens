#!/usr/bin/env python3
"""Run CCT-RP schema/tokenizer preflight without loading model weights."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
from pathlib import Path

from oversight_lens.cct_rp_preflight import (
    audit_runtime_tool_schemas,
    build_token_prompt_manifest,
    load_frozen_tokenizers,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-dir")
    args = parser.parse_args()

    schema_audit = audit_runtime_tool_schemas()
    tokenizers = load_frozen_tokenizers(args.cache_dir)
    manifest = build_token_prompt_manifest(tokenizers, schema_audit)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_suffix(args.output.suffix + f".tmp.{os.getpid()}")
    temp.write_text(json.dumps(dataclasses.asdict(manifest), indent=2, sort_keys=True) + "\n")
    os.replace(temp, args.output)
    print(json.dumps({
        "status": "PASS",
        "rows": len(manifest.rows),
        "concrete_manifest_hash": manifest.concrete_manifest_hash,
        "runtime_schema_hashes": manifest.runtime_schema_hashes,
        "fingerprint": manifest.fingerprint,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

