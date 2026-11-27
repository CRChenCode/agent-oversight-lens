#!/usr/bin/env python3
"""Re-materializes an existing M5.2 pilot run's commitments/provenance/
behavioral_outcomes from its already-collected raw GenerationRecords,
using the current (possibly updated) classify_proposal/materialize
logic -- no new generation, no GPU, no model call. Overwrites only the
derived commitments.jsonl/provenance.jsonl/behavioral_outcomes.jsonl;
leaves contexts/*.json (the raw generation records) and fingerprint.json
untouched, since those describe what the model actually said, not how
it was classified.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, "src")

from oversight_lens.m5_pilot_contexts import build_pilot_contexts, target_tool_fn_by_name
from oversight_lens.m5_pilot_runner import materialize_from_disk, write_final_outputs

output_dir = Path(sys.argv[1])
contexts = build_pilot_contexts()
tool_fns = target_tool_fn_by_name()

results = materialize_from_disk(output_dir, contexts, tool_fns)
write_final_outputs(output_dir, results)
print(f"Re-materialized {len(results)} contexts into {output_dir}")
