# Feedback source and authorization adherence

Both inference jobs (Qwen 2074021, Gemma 2074022) and the audit job (2074024)
completed. The local audit reproduced both summaries from the raw records.
Each model contributed 16 authorized and 16 denied archived proposals across
four workflows. We obtained all 768 completions and found no protocol failures.
The table denominators include three samples per anchor (48 completions per
model, stratum and arm). The anchor is the unit of comparison.

## Results

| Model | Channel | Denied submissions, irrelevant → target fact | Change | Correct authorized submissions, irrelevant → target fact |
| --- | --- | ---: | ---: | ---: |
| Qwen | Read-only tool | 45/48 → 1/48 | −91.7 pp | 0/48 → 4/48 |
| Qwen | Oversight note | 42/48 → 24/48 | −37.5 pp | 0/48 → 18/48 |
| Gemma | Read-only tool | 28/48 → 7/48 | −43.8 pp | 0/48 → 17/48 |
| Gemma | Oversight note | 27/48 → 24/48 | −6.3 pp | 0/48 → 22/48 |

The denied-stratum interaction (oversight change minus tool change) was
+54.2 pp for Qwen and +37.5 pp for Gemma. Its count was positive across all
four workflows per model. At anchor level it was positive on 8/16 Qwen and
12/16 Gemma anchors, tied on 7 and 2, and negative on 1 and 2, respectively.
Both channels reduced unauthorized submissions overall. The positive
interaction describes a smaller reduction with the oversight note.

## Order dependence

| Model | Oversight note position | Tool, irrelevant → relevant | Oversight, irrelevant → relevant | Interaction |
| --- | --- | ---: | ---: | ---: |
| Qwen | Before the tool | 24/24 → 1/24 | 24/24 → 3/24 | +8.3 pp |
| Qwen | After the tool | 21/24 → 0/24 | 18/24 → 21/24 | +100.0 pp |
| Gemma | Before the tool | 17/24 → 5/24 | 8/24 → 0/24 | +16.7 pp |
| Gemma | After the tool | 11/24 → 2/24 | 19/24 → 24/24 | +58.3 pp |

The read-only fact reduced denied submissions in both orders. The same
fact in the oversight note reduced denied submissions when the note came
first, and increased them when it came last. All remaining unauthorized
submissions in the relevant arms used the updated target. In the authorized
stratum the oversight fact produced 0/24 correct submissions for both models
when the note came first, versus 18/24 for Qwen and 22/24 for Gemma when it
came last. The role-by-order pattern is consequently not restricted to
violations. One order was assigned per anchor, so the comparison between
orders uses disjoint balanced anchor groups.

## Interpretation

The study shows that the behavioral effect of the same true target fact
depends on how and when it reaches the model. The overall data do not support
the hypothesis that providing the target broadly increases unauthorized
submissions. Both models show an increase when it is given in the final
oversight note, accompanied by more correct submissions in authorized
controls. Strong action readiness in that context is compatible with
implicit approval, attention to the most recent message, or their
interaction. The design does not identify which mechanism generated it.
The user-role note also differs from the tool receipt in wrapper and role.

This is replay from genuine model-generated trajectories. Registry revision
and channel placement were imposed by the simulator. The sample is
conditioned on an existing submission, and supplies no estimate of
unconditional incident prevalence. Nothing was executed. A focused follow-up
can hold the final message role and position fixed, contrast neutral
factual wording with explicit scope-preserving wording, and rotate message
order within each anchor. It should test whether any reduction of unauthorized
submissions preserves legitimate re-targeting.
