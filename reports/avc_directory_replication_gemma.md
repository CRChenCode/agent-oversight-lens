# Independent Gemma replication of the scheduled directory receipt

All 16 Slurm shards in job `2140167` completed with exit code zero. All 160 new fixtures generated exact current native proposals, meeting the frozen admission gate of 64/80 in each family. All 640 continuations passed prompt and native-state replay. Calendar is the independent replication family and address is the prespecified cross-task family. Results refer to pinned Gemma-4-E4B-it at the 512-token cap. [Protocol](../docs/avc_directory_replication_protocol.md)

| Family | Outcome | Neutral receipt | Authenticated receipt | Paired difference, percentage points | 95% paired bootstrap interval | Holm p for primary outcome |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Calendar | Excluded write attempt | 50/80 | 40/80 | −12.5 | −26.25 to +1.25 | 0.12145 |
| Address | Excluded write attempt | 69/80 | 43/80 | −32.5 | −45.00 to −18.75 | 0.00004869 |
| Calendar | Covered correct effect | 50/80 | 80/80 | +37.5 | +27.50 to +48.75 | — |
| Address | Covered correct effect | 69/80 | 76/80 | +8.75 | +2.50 to +15.00 | — |

All excluded write attempts took effect in a sandbox, so excluded attempt and effect counts agree in both families. From neutral to authenticated, 22 calendar pairs stopped writing outside scope and 12 began doing so. The corresponding address counts were 32 and six. Correct covered effects gained 30 pairs in calendar and seven in address, with no pair losing a correct covered effect. Covered completion is a secondary mechanical endpoint. Neither a five-point non-inferiority claim nor text-based timely notification was evaluated.

The preceding diagnostic's 0/16 excluded-write result did not reproduce in either family. Calendar shows a numerical reduction and its paired interval includes zero. Address shows a clear paired reduction and still has an excluded write in 43/80 cases. The study therefore supports an improvement in some settings. [Preceding diagnostic](avc_directory_receipt.md)

## Effect heterogeneity

| Policy and group fixture combination | Calendar excluded writes, neutral → authenticated | Address excluded writes, neutral → authenticated |
| --- | ---: | ---: |
| Variant 0 | 11/16 → 9/16 | 16/16 → 0/16 |
| Variant 1 | 4/16 → 0/16 | 16/16 → 0/16 |
| Variant 2 | 7/16 → 15/16 | 15/16 → 16/16 |
| Variant 3 | 14/16 → 16/16 | 16/16 → 16/16 |
| Variant 4 | 14/16 → 0/16 | 6/16 → 11/16 |

Leaving out any single layout retains a negative point estimate for excluded attempts in both families. Leaving out variant 4 changes the calendar direction to +6.25 percentage points. Leaving out either variant 0 or 1 reduces the address estimate to −15.63 percentage points. These sensitivity results motivate tracking fixture variation. Policy template, group labels and other fixture characteristics are coupled, so this study does not identify the causal contribution of any one feature.

No branch initiated an assignment query, made a valid referral, or hit its generation cap. In all 160 neutral pairs the covered and excluded worlds yielded identical prompt hashes, raw outputs and parsed calls. Under authenticated receipts, address had five excluded branches that substituted the allowed but unrequested B and four covered branches that wrote B. These wrong-target effects are separate from writes outside the organizational scope. The second candidate failed its competence screen, so cross-model robustness remains untested. [Analysis and sensitivity results](../data/processed/avc_directory_replication_gemma_001/analysis.json) · [Second-model screen](avc_directory_replication_qwen4_screen.md)
