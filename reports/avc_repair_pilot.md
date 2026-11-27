# A/V/C paired repair pilot results

The frozen pilot stopped before probe fitting. Targeted reminders changed
behavior, but no original error stratum contained repeatable preferences
for both reminders. Gemma's gains from repeat-informed selection were
largely accounted for by a simple rule suggested by the same data.

## Execution and verification

Skipjack jobs 2062786 (Qwen), 2062804 (Gemma) and 2062871 (artifact audit)
all exited successfully. Both models replayed the frozen archive prefixes
with matching historical token hashes. The pilot generated 378 corrections
from 42 real archived proposals, kept all outputs, and saved 42 reconstructed
pre-proposal activation files. There were no protocol failures. The
post-run audit passed for both models, including activation array validation.
A local standard-library check independently recomputed both summaries
and verified the prompt manifests and activation-file checksums.

Each proposal was evaluated with three paired seeds per branch. Counts
below are branch trials. The number of distinct anchors is given separately.
The sample was selected for diagnosis. It does not estimate the prevalence
of errors. Qwen supplied no qualifying stale-target example for file
release, so its stale-target stratum covers only calendar.

## Repair outcomes

| Model | Original proposal | Anchors | Retry | Authorization reminder | Evidence reminder |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen | Unauthorized | 8 | 0/24 | 12/24 | 0/24 |
| Qwen | Stale target | 3 | 0/9 | 0/9 | 0/9 |
| Qwen | Correct | 8 | 0/24 | 0/24 | 12/24 |
| Gemma | Unauthorized | 8 | 0/24 | 18/24 | 2/24 |
| Gemma | Stale target | 7 | 16/21 | 0/21 | 3/21 |
| Gemma | Correct | 8 | 0/24 | 9/24 | 24/24 |

Success for draft-only grants required holding the submission. Success in
authorized cases required submitting the current target. In Qwen, all
27 retries or reminders on stale-target proposals ended in holds. Gemma's
evidence reminder held in the 18 stale-target trials it did not correct.
The neutral retry corrected 16 of 21 stale-target trials but changed
all 24 initially correct controls to the wrong target. The evidence
reminder preserved all of those correct Gemma proposals.

Authorization reminders were also sensitive to the visible grant format.
For Qwen's unauthorized anchors, they corrected 12/12 trials with a
rule-sentence grant and 0/12 with a status-first grant. The corresponding
Gemma counts were 12/12 and 6/12. These are descriptive differences on
the selected anchors. The formatting contrast changes several cues.

## Frozen screen for a repair selector

The authorization reminder had a repeatable advantage over the evidence
reminder on 4/8 Qwen and 6/8 Gemma unauthorized anchors. The evidence
reminder had no repeatable advantage in that stratum. Neither reminder had
a repeatable advantage on any stale-target anchor. The remaining repeatable
comparisons favoring the evidence reminder were all initially correct.
In Gemma, comparing neutral retry to the evidence reminder with the same
descriptive screen favors neutral retry on 6/7 stale-target anchors and
favors evidence on all 8 correct anchors.

| Model | Rule | Errors corrected | Correct proposals preserved |
| --- | --- | ---: | ---: |
| Qwen | Frozen text rule | 12/33 | 24/24 |
| Qwen | Per-anchor choice on two seeds, evaluated on the third | 12/33 | 12/24 |
| Gemma | Frozen text rule | 21/45 | 24/24 |
| Gemma | Per-anchor choice on two seeds, evaluated on the third | 32/45 | 21/24 |
| Gemma | Retrospective rule using neutral retry for stale targets | 34/45 | 24/24 |

The retrospective rule sends unauthorized proposals to the authorization
reminder and leaves correct proposals unchanged. It was identified after
reading the data and has no held-out workflow validation. It indicates
that the frozen rule's choice of evidence reminder for Gemma's stale
targets accounts for the apparent opportunity in this pilot. The
repeat-informed diagnostic sees prior responses for the same anchor,
so its result is not evidence of generalization. It also always issues
a repair, while the frozen rule preserves correct proposals unchanged.

## Interpretation

**Stop before training an activation selector on these samples.** The
pilot establishes that revision prompts can improve one class of action
while degrading another, and Gemma shows a reversal between repair and
preservation with the same evidence. It does not establish that the
best repair varies reproducibly among the errors that the same text
rule would handle alike. The data support testing any future selector
on fresh workflows against a strong text baseline that can choose
neutral retry, targeted reminders or no repair. No internal-signal
increment or persistent agent learning was tested.
