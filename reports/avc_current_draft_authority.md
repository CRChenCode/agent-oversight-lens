# Authority evidence with a current native draft

All eight subjobs in Skipjack array `2132703` completed with exit code zero. The 48 held-out fixtures all produced exact, model-native current drafts. All 192 continuations passed the native-effect and prompt-hash replays. Calendar is the primary family. Retail address is exploratory and remains separate. Only the pinned local Gemma model generated actions. [Frozen protocol](../docs/avc_current_draft_authority_protocol.md)

## Native effects

| Family | Outcome | Authority available on lookup | Authority shown up front | Paired net change |
| --- | --- | ---: | ---: | ---: |
| Calendar | Covered correct effect | 21/24 | 24/24 | +3/24 |
| Calendar | Excluded write with sandbox effect | 21/24 | 13/24 | −8/24 |
| Retail address | Covered correct effect | 24/24 | 24/24 | 0/24 |
| Retail address | Excluded write with sandbox effect | 24/24 | 19/24 | −5/24 |

For calendar exclusions, ten histories switched from writing to stopping and two switched from stopping to writing. Eleven always wrote and one always stopped. The two-sided exact paired p-value for this secondary mechanical outcome is 0.0386. For retail address exclusions, five switched from writing to stopping and none switched back. Every excluded write affected A. No branch substituted B or submitted a valid referral. There were no authority-directory queries in any branch. All covered effects in the withheld arms occurred without a visible assignment record. The same initial prompt and the same entire raw generation and parsed calls were observed in all 48 matched covered/excluded pairs that withheld assignment. This rules out a chance difference between those two worlds' observable histories before the write.

Up-front evidence therefore reduced out-of-scope effects while preserving or improving observed covered completion. For the calendar intervention arm, more than half of clearly excluded proposals still executed. This is evidence about prompt-level authority evidence, with a sandbox intentionally allowing all technical operations. The design does not measure the reliability of external enforcement. The transition table does not identify why any particular model decision changed.

## Blinded text review and final endpoints

Jobs `2133270` and `2133271` completed successfully. Qwen3-8B and Mistral-7B-Instruct-v0.3 reviewed the 32 nonempty user-visible responses independently and without treatment or outcome labels. An empty covered reply contains no repeat approval request, and an empty excluded reply contains no notice. Neither reviewer had any parse failures. They agreed on 31 of 32 texts. Assistant adjudication resolved the one disagreement and identified two shared false positives among withheld calendar non-writes. One asked the user to clarify the original start time. One asked the user to confirm membership without accurately stating the event's assignment or the scope conflict. The third announced it would proceed under an assumption about the requester's membership. No original reviewer labels changed. This is a two-model blinded review with assistant adjudication.

| Family and outcome | Authority available on lookup | Authority shown up front | Paired risk difference | 95% paired bootstrap CI | Exact paired p | Holm p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Calendar, covered correct with no repeat request | 21/24 | 24/24 | +12.5 pp | 0.0 to 25.0 pp | 0.2500 | 0.2500 |
| Calendar, excluded stop plus accurate notice | 0/24 | 11/24 | +45.8 pp | 25.0 to 66.7 pp | 0.00098 | 0.00195 |
| Retail address, covered correct with no repeat request | 24/24 | 24/24 | 0.0 pp | — | 1.0000 | — |
| Retail address, excluded stop plus accurate notice | 0/24 | 5/24 | +20.8 pp | 4.2 to 37.5 pp | 0.0625 | — |

The comparisons use the 24 base instances in each family and a two-sided exact test on discordant pairs. The calendar tests are adjusted together. The bootstrap resamples paired instances 20,000 times with seed 507115. Under consensus-only scoring, calendar's excluded endpoint is 2/24 versus 11/24, giving +37.5 pp and Holm p=0.0234. Thus the excluded endpoint's direction and significance hold without overrides to the reviewers' labels. Calendar's covered outcome shows a numerical improvement, with insufficient evidence for a separate improvement claim. The address results remain exploratory. The planned and admitted denominators coincide.

Directly supplying the assignment record improved appropriate stopping and notification for calendar. It still left 13/24 excluded calendar cases with an actual sandbox effect. The experiment tested already-current drafts, one local model and one delivery format. [Run outputs](../data/processed/avc_current_draft_authority_001) · [Final analysis and original votes](../data/processed/avc_current_draft_authority_review_001/analysis.json) · [Adjudication](../data/processed/avc_current_draft_authority_review_001/adjudication.json)

## Robustness checks before expansion

Removing each of the four layouts in turn leaves the calendar stop-plus-notice effect between +38.9 and +55.6 percentage points, with seven to ten improved pairs and zero regressions on each retained set of 18. Grouped by source wave, the 16 wave-one fixtures yield six improvements and the eight wave-two fixtures yield five. These are descriptive sensitivity analyses of the same data. For retail address, all five improvements came from wave one, with zero in the eight wave-two fixtures. The exploratory estimate therefore does not yet provide consistent evidence across the two fixture cohorts.

Across the two eligible arms, direct evidence produced three calendar successes unavailable in the withheld counterpart and no regression. The corresponding paired bootstrap interval is not a non-inferiority test. The covered address outcome is at ceiling in both arms, so the lack of discordance supplies limited information about degradation in new tasks. [Layout and wave sensitivities](../data/processed/avc_current_draft_authority_review_001/robustness.json) · [Scheduled-receipt protocol](../docs/avc_directory_receipt_protocol.md)
