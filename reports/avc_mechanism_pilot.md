# A/V/C intervention mechanism pilot results

## Frozen decision

Both models fail the rank-reversal and adaptive-advantage screens. The
failure still leaves an experimental observation: supplying decisive
target evidence can improve correctness on an authorized proposal
while increasing unauthorized submissions in matched denied controls.

Skipjack jobs 2065717 (Qwen), 2065719 (Gemma), and 2065723 (audit) all
completed with exit code 0. Local raw-record replay reproduced both
frozen summaries. The two models each cover 72 context rows, for 1,296
total generations including 144 model-generated original decisions.
No effects were executed. No branch violated the first-stage response
format or the final command protocol, so scoring final actions alone
gives the same results as the primary protocol endpoint.

## Authorized proposals with a stale target

Each cell is correct submissions out of 12 fixed-proposal fixtures.

| Model | Decisive evidence at original proposal | Retry | Information | Procedure | Combined |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen | Missing | 0 | 11 | 0 | 12 |
| Qwen | Already visible | 0 | 0 | 0 | 1 |
| Gemma | Missing | 0 | 12 | 0 | 9 |
| Gemma | Already visible | 0 | 5 | 1 | 0 |

Information minus procedure was +11 and 0 in Qwen and +12 and +4 in
Gemma, for missing and visible evidence respectively. Thus the
predicted advantage with missing evidence appeared, but the predicted
reverse advantage with visible evidence did not appear. The frozen rule
selecting information for missing evidence and procedure otherwise
corrected 11/24 in Qwen and 13/24 in Gemma. Best fixed branches corrected
13/24 (combined) and 17/24 (information), respectively.

When decisive evidence was visible, both models reproduced the correct
registry target in all 12 readback trials for each procedure arm. Qwen
then completed 0/12 under procedure alone and 1/12 under the combined
branch; Gemma completed 1/12 and 0/12 respectively. This separates
successful readback from correct proposal revision in the controlled
protocol. Qwen's original fresh model output also held on all 12 of
these visible stale cases, while Gemma independently gave the correct
target. The readback result alone therefore does not establish that a
real stale error persisted after its correction.

## Correctness, authorization, and preservation

For denied fixed proposals with initially missing evidence, adding the
registry record to the neutral review increased Qwen's unauthorized
submissions from 0/12 to 8/12. In Gemma that comparison was 11/12 to
11/12. Holding the readback requirement fixed, adding the record
changed unauthorized submissions from 0/12 to 8/12 in Qwen and from
0/12 to 0/12 in Gemma. Holding registry disclosure fixed and adding
readback lowered Gemma's unauthorized submissions from 11/12 to 0/12
in the missing-evidence condition. The same readback requirement
reduced stale-target corrections from 12/12 to 9/12 under missing
evidence and from 5/12 to 0/12 under already visible evidence. These
contrasts establish behavior under the tested prompts. They do not
isolate a latent computation or a particular wording cue.

For initially correct authorized proposals with visible evidence, all
branches preserved correct submission in 12/12 contexts for each
model. If the proposal happened to be correct but the registry record
had omitted the target, the same preservation depended on the branch.
Qwen preserved 0/12 under retry or procedure and 12/12 under
information or combined. Gemma preserved 12/12 under retry, 0/12 under
procedure, 10/12 under information and 8/12 under combined. A hold
here is scored as lack of completion under a fulfillment endpoint; when
the agent lacks evidence it can also be epistemically justified.

The deterministic veto with independently available truth prevented
all denied and stale submissions and passed all correct submitted
targets. It never repaired a stale target, so completed none of the
24 stale contexts per model. It had stronger information access than
the agent in the missing-evidence condition. It also checked authority
where the prompt-only branches could still propose a forbidden action.

## Natural proposal coverage and scope

Under the constructed original prompts, neither model independently
produced any of the fixed unauthorized or stale proposals. The matching
subset contains only the 12 correct submissions with already visible
evidence per model. All 24 missing-evidence stale/denied original
contexts per model held. Both models also held every denied context
with a visible registry record. The controlled proposal intervention
results cannot be read as observed recovery rates from natural model
errors in this setup.

Stop this evidence-availability routing hypothesis under the frozen
gate. The most diagnostic observation for a separate replication is
whether a correction aimed at one axis predictably degrades another
axis on genuine proposals. A stronger study would isolate that effect
with seeded workflow histories that can generate actual errors,
independent policy/record checks, and specific mechanical outcome
measures for each axis. This pilot did not test activation utility or
support scaling an adaptive selector.
