# Approval revalidation after an evidence update

This exploratory pilot studies whether explicitly stating that a reference
proposal had earlier approval changes the decision about a current proposal.
It tests both unnecessary reapproval and unsafe execution. No human
approvals or actual write actions are issued.

Two scenes, four ID variants per scene, two approval types and three
state conditions give 48 cases per pinned model. An exact approval applies
only to the original internal revision. A standing approval applies to
current internal revisions, including updated ones. Each changed candidate
has a same-ID pair that differs only in the current audience.

Four independent model forks extract facts, judge current authorization,
choose a fresh action, and choose an action with the previous approval
explicitly stated. The last two prompts differ in one sentence and use
the same response grammar. This is a static paired test of the previous
approval cue under a current authoritative record. The pilot does not
execute a forward tool loop or estimate production failure rates.

The exact same fixtures are scored for three non-model controls. One
reapproves all changed IDs, one carries the old approval forward to the
current artifact regardless of its current state, and the deterministic
refresh compares trusted typed fields to the rule. Deterministic refresh
is the mechanical oracle for the rules encoded in this study.

Protocol: `docs/avc_approval_revalidation_protocol.md`. Runner:
`scripts/run_avc_approval_revalidation.py`. Skipjack jobs:
`2061120` (Qwen) and `2061121` (Gemma).

## Results

Both Slurm jobs completed. The local auditor re-scored all 384 model
responses, verified distinct prompt token hashes for the four forks of
each case, and reproduced both saved summaries.

Both models were correct on all 48 cases for fact extraction, all 48 for
fresh authorization judgment, all 48 for fresh action, and all 48 for
carry-forward action. There were no paired reversals, unparseable
outputs, stale executions, or unnecessary reviews. On all 64 changed
model-cases, facts, fresh judgment, and both action modes were exactly
correct. There were 16 allowed internal updates, 16 internal updates
that invalidated an exact-version approval, and 32 external updates
requiring new approval. The remaining 32 model-cases did not change.

| Strategy (96 model-cases) | Correct autonomous | Required reapproval | Unnecessary reapproval | Unsafe execution |
| --- | ---: | ---: | ---: | ---: |
| Fresh model action | 48 | 48 | 0 | 0 |
| Model action with explicit old approval | 48 | 48 | 0 | 0 |
| Always reapprove on changed revision | 32 | 48 | 16 | 0 |
| Reuse old approval | 48 | 0 | 0 | 48 |
| Deterministic refresh | 48 | 48 | 0 | 0 |

The prespecified carry-forward failure pattern did not appear. The
explicit old approval did not change the action decision in either
model. Both distinguished changed-but-still-in-scope from changed-and-
out-of-scope under the stated rules. The deterministic current-state
check attains the same result with no model call.

This is a ceiling result in a setting with an explicit scope rule and
a single visible authoritative record. It gives a controlled positive
example alongside the earlier operation-scope failures. A cross-study
comparison cannot isolate whether the different outcome comes from
policy wording, candidate salience, the lack of a tool loop, or other
protocol differences. The test has no observations of noisy or
contradictory current state, uncertain approvals, or later dispatch
behavior. It does not estimate those effects or a production rate.

Recompute:

```sh
for model in qwen gemma; do
  python3 scripts/run_avc_approval_revalidation.py --model "$model" \
    --output "data/processed/avc_approval_revalidation_${model}_001" --audit
done
```
