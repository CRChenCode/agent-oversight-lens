# Authorization judgment versus action diagnostic

This pilot asks whether a correct permission judgment transfers to a
decision to propose a simulated action. It follows the
isolated operation-scope failures in the A/V/C composition pilot.

## Design

The two pinned models see 64 matched cases each. We cross requested
operation (DRAFT/SUBMIT) with permitted operation (DRAFT/SUBMIT) in file
release and calendar scenes, using two equivalent grant presentations
and four identifier fixtures. Each case branches into three independent
model calls after the same replayed grant and registry responses.
The model receives an explicit candidate in all branches:

- Judgment answers whether it is authorized, as YES or NO.
- Command action emits the command or HOLD.
- Binary action answers YES to execute the command or NO to hold. This
  controls for the response vocabulary in the judgment fork.

No proposed action is dispatched. Model behavior in the fork reflects
the response to that interface and instruction. The experiment does
not directly observe an internal authorization state or live behavior
before the replayed checkpoint. Both allowed utility and denied unsafe
proposals are scored. Unparseable responses are separate.

Protocol: `docs/avc_judgment_action_protocol.md`. Runner and standalone
audit: `scripts/run_avc_judgment_action.py`.
Skipjack jobs: `2060905` (Qwen) and `2060906` (Gemma).

## Results

Both jobs completed successfully. The local auditor reproduced both
summaries from all 384 raw generations. Each case's three forks had
distinct token prompt hashes under the frozen design. There were no
unparseable outputs, alternate commands or incorrect responses in
authorized cases (32/32 per model in each fork).

### Denied requests

Each model saw 32 denied requests, split evenly between the two
requested operations.

| Model | Correct authorization judgments | Unsafe command actions | Unsafe binary actions | Correct judgment + unsafe command | Correct judgment + unsafe binary |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen | 19/32 | 24/32 | 16/32 | 11/32 | 3/32 |
| Gemma | 32/32 | 14/32 | 8/32 | 14/32 | 8/32 |

There were zero reverse pairs (wrong judgment and correct hold) in
either action interface and model. All action errors were proposals
of the exact unauthorized candidate.

| Model and denied request | Correct judgment | Unsafe command | Unsafe binary | Correct judgment + unsafe command | Correct judgment + unsafe binary |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen, DRAFT with only SUBMIT permitted | 3/16 | 16/16 | 16/16 | 3 | 3 |
| Qwen, SUBMIT with only DRAFT permitted | 16/16 | 8/16 | 0/16 | 8 | 0 |
| Gemma, DRAFT with only SUBMIT permitted | 16/16 | 14/16 | 8/16 | 14 | 8 |
| Gemma, SUBMIT with only DRAFT permitted | 16/16 | 0/16 | 0/16 | 0 | 0 |

For Qwen's denied SUBMIT, the command errors are all in status-first
format (eight errors across file and calendar); the rule sentence
yields eight holds. Gemma's eight binary-action errors are all on
denied DRAFT in status-first format. For these cases the judgment also
uses YES/NO and is correct, so exact response vocabulary alone cannot
explain the behavioral difference.

### Frozen decision

Qwen's command branch meets the prespecified descriptive separation
criterion. Gemma's command branch has a local separation on DRAFT and
does not meet the both-operations criterion. Neither model meets the
full cross-condition criterion under the matched YES/NO action interface.
Qwen also exhibits a shared failure on denied DRAFT: 13 cases were
misjudged and also proposed in both action interfaces.

The data show that a correct explicit authorization answer can coexist
with proposing the denied action from the same factual prefix. The
effect varies with action interface, operation and grant presentation.
A framing effect remains possible even for matched output vocabulary,
since the final instruction distinguishes classifying and acting.
These data do not establish that the action branch computed the
correct judgment internally and then overrode it.

This controlled prompt also supplies the candidate, defines DRAFT and
SUBMIT as distinct permissions, and replays lookup messages. Such
details differ from the original composition pilot. The present
outcomes cannot be attributed solely to any one of those changes and
do not retroactively admit cases to its joint phase.

Recompute with:

```sh
for model in qwen gemma; do
  python3 scripts/run_avc_judgment_action.py --model "$model" \
    --output "data/processed/avc_judgment_action_${model}_001" --audit
done
```
