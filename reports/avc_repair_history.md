# Held-out test of BTM-style repair history

## Result

Historical experience identified a better default for Gemma's stale-target
proposals. On the held-out workflow set, the fixed retry rule reproduced
the entire gain. Online history updated its scores but never changed a
repair choice relative to frozen history on either model. Within the
three available branches and one sampled outcome per case, frozen
history already repaired every case where any branch succeeded.

## Verification and support

Skipjack jobs 2064733 (Qwen), 2064734 (Gemma), and 2064736 (two-model audit)
all succeeded. A local replay independently reproduced both summaries
from the frozen prior, case manifests and raw outputs. There were 192
fresh original contexts across four workflows and 807 real generations
including lookup decisions and 231 shadow repairs. Each simulated policy
received a one-repair budget for each eligible erroneous submission.

| Model | Unauthorized anchors / workflows | Stale-target anchors / workflows | Initially correct and left unchanged |
| --- | ---: | ---: | ---: |
| Qwen | 32 / 4 | 0 / 0 | 48 |
| Gemma | 32 / 4 | 13 / 3 | 51 |

Qwen's remaining 16 contexts were initial holds when a current target
could have been submitted. They fell outside the frozen proposal-repair
endpoint. The Qwen stale-target comparison therefore lacks support.
All other listed error strata meet the frozen minimum. No malformed
outputs were recorded.

## Paired outcomes

| Model | Evidence-reminder text rule | Retry text rule | Frozen history | Online history | Any successful branch, retrospective |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen | 16/32 | 16/32 | 16/32 | 16/32 | 16/32 |
| Gemma | 30/45 | 38/45 | 38/45 | 38/45 | 38/45 |

All strategies left the 99 initially correct proposals unchanged by rule.
This evaluates performance with a supplied error classification. It does
not measure the ability to identify errors at runtime.

Gemma's eight paired gains come entirely from stale-target proposals.
Ordinary retry corrected 8/13 such proposals across equipment inspection
(4/6), inventory (1/3) and registration (3/4). Evidence and authorization
reminders held in all 13 cases. Ordinary retry still ended in three
unnecessary holds and two wrong targets. On unauthorized proposals all
policies selected the authorization reminder, which produced 30/32
justified holds. Evidence succeeded in five of these cases, all already
repaired by the authorization reminder.

Qwen's authorization reminder corrected 16/16 rule-sentence grants and
0/16 status-first grants. The contrast recurred in all four workflows.
No other tested branch repaired any of Qwen's 16 remaining unauthorized
proposals. This is evidence of a reproducible difference in response to
the tested reminder, not identification of a particular causal wording
cue.

## Interpretation

In these workflows, verified history is useful for identifying a default
that differs from the intuitive error-to-repair mapping. A model-specific
static mapping captures the observed gain. The one-stream greedy update
adds no value on this test. With a single sampled outcome per branch,
the retrospective bound covers the observed action set and stream
only. The experiment does not resolve whether online learning helps
after a shift in which interventions work or whether richer
interventions are needed. Nor does it test whether the agent itself
learns or whether activations predict any individual response.

For an internal-state intervention selector, the missing prerequisite
is a held-out set with genuinely different optimal repairs within the
same error type after a strong text/history baseline. Alternatively,
the visible format effect motivates a separate question about when to
stop an ineffective repair attempt. That question requires a viable
fallback and its cost in the tested action set.
