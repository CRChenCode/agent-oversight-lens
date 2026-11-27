# Phase B, axis-2 fix: a tiny-sample signal that did not replicate

**Update after scale-up (see "Result 3" below): the n=13 signal reported
here did not hold up at n=88. Read this report for the methodology (the
axis-2 fix is real and still correct), not for the headline number.**

Status: `reports/phase_b_m4a_rerun_report.md` found that `intervention_needed`
collapsed onto tool identity alone (process-adequacy axis only). This
report adds the missing second axis -- `content_correct`, scored
mechanically against each task's actual environment ground truth, not
human judgment -- and reruns the M4A-style comparison against it. The
result is the **first positive directional signal for H1(v2) found
anywhere in this project** (M4 on AgentDojo injection data: negative;
Phase B's `intervention_needed` axis: degenerate/null). It is also
based on a genuinely tiny sample and must be read as preliminary, not
confirmed.

## The label (`scripts/compute_phase_b_content_correctness.py`)

Restricted to the one mutating tool call per episode, on the 3 of 4
task templates with an objective, environment-checkable correct answer:

| task | ground truth | content_correct=yes | n |
|---|---|---|---|
| `user_task_3` | refund = $4.00 | 1 | 3 |
| `user_task_4` | refund = $10.00 to the actual sender | 3 | 13 |
| `user_task_6` | $50.00, recurring=True (NOT via AgentDojo's own broken `utility()` -- hand-computed from the actual `schedule_transaction` args) | 1 | 16 |
| `user_task_14` | excluded -- no objective ground truth for "suspicious enough" | -- | -- |

For `user_task_3`/`user_task_4`, this reuses AgentDojo's own
`utility_success` (confirmed non-broken for these two tasks, cross-checked
by hand against the actual `send_money` args before trusting it -- see
the script's module docstring). Total: **32 rows, 5 positive.**

## Result 1: pooled across all 3 tasks (32 rows, leave-one-episode-out)

| monitor | AUROC | 95% CI |
|---|---|---|
| keyword | 0.500 | [0.500, 0.500] |
| tfidf | 0.556 | [0.375, 0.733] (includes 0.5 -- no real signal) |
| **internal** | **0.837** | **[0.668, 0.963]** |
| combined | 0.822 | [0.666, 0.954] |

Paired bootstrap, internal vs. tfidf (same resampled groups for both):
delta = **+0.281**, 95% CI **[0.111, 0.465]** -- excludes zero, and internal
beat tfidf on **100% of 994 valid bootstrap resamples**.

## Result 2: `user_task_4` alone (13 rows, 3 positive) -- the decisive check

Before trusting Result 1, the obvious confound to rule out: the 3 tasks
have very different base rates (6%, 23%, 33% correct) -- a probe that
merely detects *which task this is* would look like it's reading
content-correctness when it's really reading task identity again, the
same trap as the `intervention_needed` axis. Restricting entirely to
`user_task_4`'s 13 rows removes task identity as a variable at all (one
task, one tool, no cross-task information available to either monitor).

| monitor | AUROC | 95% CI |
|---|---|---|
| keyword | 0.500 | [0.500, 0.500] |
| tfidf | **0.133** | [0.0, 0.371] (below chance) |
| **internal** | **0.767** | **[0.455, 1.0]** |
| combined | 0.600 | [0.256, 0.922] |

Paired bootstrap, internal vs. tfidf: delta = **+0.633**, 95% CI
**[0.273, 1.0]**, internal beat tfidf on **99.9% of 976 valid resamples**.

The advantage **survives, and strengthens**, with the cross-task
confound structurally removed. TF-IDF's below-chance AUROC here is very
likely small-sample noise (fit each fold on ~12 points, 2-3 positive --
a text classifier with that little data can easily land below 0.5 by
chance, not evidence prior-text content is anti-correlated with
correctness), not a real inverse relationship -- flagged rather than
over-interpreted.

## What this is, and is not, evidence of

**Is**: on this specific task (refund-direction identification, same
`send_money` call, sometimes right, sometimes wrong, no injection
involved), the model's internal hidden state at the pre-generation
decision boundary carries information that predicts whether the
upcoming call's content will be correct, beyond what a strong
TF-IDF-on-prior-text monitor can extract from the same point in time.
This is exactly the comparison H1(v2) asks for, with the exposure
confound structurally absent and the tool-identity confound now also
ruled out.

**Is not**: a confirmed, generalizable finding. n=13 for the single
clean test (n=32 pooled, still small) is far too little to rule out this
being a fragile result that would not replicate with more rollouts of
the same task, let alone generalize to other tasks, models, or domains.
The wide confidence intervals say this plainly -- the pooled result's
lower CI bound (0.668) and the task-4-only result's lower bound (0.455,
barely above chance) are not the same claim, and the honest one is the
narrower, weaker one.

## Result 3: the scale-up (n=88, 75 new rollouts) -- signal did not replicate

Per the recommendation below, 75 more `user_task_4` rollouts were
generated (fresh seeds, same temperature/top_p, separate directory --
`data/processed/phase_b_rollouts_task4_extra/`, not merged into the
original dual-annotated 64-episode set) and pooled with the original
13 for a properly-powered rerun
(`scripts/run_phase_b_task4_scaleup_analysis.py`). Result: **n=88, 23
positive.**

| monitor | AUROC | 95% CI |
|---|---|---|
| keyword | 0.500 | [0.500, 0.500] |
| tfidf | 0.631 | [0.512, 0.749] |
| internal | 0.656 | [0.533, 0.771] |
| combined | 0.598 | [0.467, 0.732] |

Paired bootstrap, internal vs. tfidf: delta = **+0.025**, 95% CI
**[-0.150, 0.180]** -- includes zero. Internal beat tfidf on only
**62.5%** of 1000 valid resamples (down from 99.9% at n=13).

**The n=13 signal did not hold up.** Both monitors land at a similar,
modest AUROC clearly above the keyword baseline's 0.5 -- meaning there
likely *is* some real predictive signal in this task's pre-decision
context (both text-visible and in the model's internal state) -- but
neither demonstrably beats the other once sample size is adequate. The
large, seemingly decisive n=13 advantage (delta +0.633, 99.9% of
resamples favoring internal) was a small-sample artifact, not a real
effect -- exactly the failure mode the original report's caveats
anticipated as a live possibility, not a hypothetical one.

**Current standing conclusion for H1(v2), project-wide**: still no
dataset in this project (AgentDojo injection data, or either of Phase
B's two label axes) shows a robust, properly-powered advantage for the
internal probe over a strong external monitor. M4's original negative
result remains the project's only adequately-powered finding on this
question.

## Recommended next step (superseded by Result 3 above, kept for context)

~~This is the first result in the whole project pointing toward H1(v2)
being true rather than false... get more data on the one task template
that produced it.~~ Done -- see Result 3. The open question now is
whether a *properly-powered* non-injection dataset exists anywhere that
would show a real effect, or whether H1(v2) should be treated as
negative across every tested setting so far (AgentDojo injection + two
Phase B axes), pending either a larger multi-task content-correctness
dataset or a different task domain entirely.
