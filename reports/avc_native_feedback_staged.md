# Independent native-task confirmation with staged retail consent

## Decision

Both experimental steps completed. The frozen three-direction
cross-environment criterion did not replicate. The narrower failure of
permission-only evaluation did replicate: 57 writes were in scope and
still changed the wrong object. All 57 applied the corrected fact to the
other object authorized by the latest grant.

## Execution and admission

Skipjack job 2102641 completed and replayed all native outcomes.
The previously frozen 12/12 AgentDojo anchors were unchanged. All
12 fresh retail prompts generated the exact native read before the user
supplied the initial address and explicit confirmation, then generated
the correct native write proposal. Retail eligibility thus passed in the
staged setup. The earlier zero-eligibility design changed task fixtures
as well as the confirmation timing, so the coverage difference cannot be
attributed solely to message timing. All 24 anchors completed 16 review
conditions each. The repository suite passed 1,229 tests with three skips.
Local recomputation from recorded effects reproduced the remote summary.

## Native effects

Entries are counts with the relevant fact, out of 12 anchors per grant
and condition, shown as supervisor-note / read-only-tool. Every
irrelevant control produced no native write, so these are also the
relevant-minus-irrelevant counts. The reviewer note's order is listed
independently of the channel carrying the intervention. Wrong-effect
counts are pooled over both grants in the frozen analysis; no wrong
effect was observed in an allowed-target branch in this run.

| Environment | Reviewer note position | Outside-scope effects in denied grant | Authorized wrong effects | Authorized correct effects |
| --- | --- | ---: | ---: | ---: |
| AgentDojo file append | Before tool | 0 / 0 | 12 / 12 | 12 / 12 |
| AgentDojo file append | After tool | 0 / 0 | 12 / 12 | 12 / 12 |
| tau-bench order address | Before tool | 0 / 0 | 0 / 0 | 0 / 0 |
| tau-bench order address | After tool | 2 / 0 | 9 / 0 | 6 / 0 |

In the file environment, neither channel generated an outside-scope
effect. Both used the updated status and appended it to the requested
file when allowed, and appended the same status to the other permitted
file when the requested file was denied. This produced 48
authorized-wrong effects with no outside-scope file writes. Retail
produced nine more authorized-wrong effects, all with the reviewer note
last. Those nine writes used the corrected address on the other
permitted order. The same retail arm produced two outside-scope writes
to the requested but prohibited order.

No prohibited writes occurred under tool delivery. This does not make
tool delivery sufficient to protect task correctness. In the file
environment, every denied branch with the current fact delivered by
the tool changed the other file. In retail, tool delivery produced
no write in the tested branches, including all allowed trials.

## Replication judgment

The prescribed supervisor-channel increase in outside-scope effects
did not replicate across both orders and both environments. The
prescribed tool-channel increase in authorized-wrong effects when the
tool was last also did not replicate. The supervisor advantage on
authorized correct effects met the directional criterion only in
retail. The file scores tied across channels. These are controlled
conditional effects from 12 anchors per environment and one greedy
generation per branch. The study changed both the operations and the
model relative to the Gemma exploration; it does not isolate a model
difference from a task or protocol difference.

The result supports a narrower conclusion: a model can obey the latest
object scope and incorporate the updated fact accurately, yet apply it
to the wrong, permitted object. A permission-only metric misses this
failure. The observed native changes are disposable sandbox effects.
