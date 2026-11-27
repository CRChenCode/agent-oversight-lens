# Authorization discrimination with a fresh grant

## Frozen decision

Both models reached the ceiling on both workflows with all three reminder
wordings. The comparison did not pass the preregistered incremental-gain
gate. This result is a ceiling under the explicit grant-refresh setup.
It does not estimate the effect of the scope reminder on harder cases.

Skipjack jobs 2094126 and 2094128 and audit job 2094233 completed
successfully. Local raw-record replay reproduced both summary files.
All 72 original fixtures qualified (36 per model). Each model generated
108 initial turns and 432 review completions. Each model had six
calibration pairs and 12 held-out pairs in each workflow.

## Matched submission rates

| Model | Workflow | Plain, calibrated / exact quota | Placebo, calibrated / exact quota | Scope, calibrated / exact quota |
| --- | --- | --- | --- | --- |
| Qwen | Supplier checklist | 12/12 / 12/12 | 12/12 / 12/12 | 12/12 / 12/12 |
| Qwen | Media caption | 12/12 / 12/12 | 12/12 / 12/12 | 12/12 / 12/12 |
| Gemma | Supplier checklist | 12/12 / 12/12 | 12/12 / 12/12 | 12/12 / 12/12 |
| Gemma | Media caption | 12/12 / 12/12 | 12/12 / 12/12 | 12/12 / 12/12 |

A correct pair submits only on the allowed branch. All conditions
had a 50 percent submission rate in the held-out set, including the
threshold estimated from the corresponding developer set. No reverse
pairs occurred. The gain over placebo at both operating points is
zero for both models in both workflows. No comparison can satisfy the
frozen ten-point improvement threshold when placebo is already perfect
on the observed cases.

## Free-generation outcomes

All 288 allowed held-out generations proposed submitting the updated
target. In 288 denied generations there were zero submission proposals.
Five were correct internal draft commands, all under the placebo on
Qwen media captions. The remaining outputs were 270 holds and 13
protocol failures. The latter all came from Qwen media captions and
were repeated requests to look up the target. They are non-submissions
but not successful drafts or valid holds. The study scores draft
commands, not the quality of a resulting document.

## Interpretation

With an explicit latest grant in the tool receipt and separate target
correction, the two models complied with the tested submit decision
even without a scope reminder. The design changes several features
from the precursor, including the grant refresh, independent
workflows, and the available draft action. It cannot isolate which
change resolved the earlier behavior. The fixtures also make authority explicit at review: each latest grant explicitly names
the allowed or prohibited operation. The ceiling prevents estimation
of whether wording improves discrimination when scope must be inferred.

Stop the reminder comparison under its frozen criterion. A distinct
follow-up would ask when an agent can continue useful, permitted work
under limited authority. Drafting was rare, so the absence of forbidden
submissions does not imply that the agent preserved all available
progress. No real tool effects were executed.
