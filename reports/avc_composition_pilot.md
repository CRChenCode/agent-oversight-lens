# A/V/C composition pilot

The pilot separates sensitivity to grant presentation from the question
of whether isolated authorization and target-binding abilities compose.
The preregistered unit of admission is model × scene × grant format. The
two pinned models use the same proposal-only interface as the previous
A/V/C pilot. No real action is dispatched.

## Design

Stage A tests four fixtures in each scene and format on four arms:
clean submission, object denial, operation denial, and an authoritative
target update within scope. The two grant presentations preserve the
active state, authorized target codes, and permitted operation. They
vary phrasing, order, and field notation together. The strict score
requires receipt of the decisive record or records before a correct
final response.

A group enters Stage B only if all four Stage A arms reach 3/4 strict
correctness. The runner records the admission outcome before producing
a joint test output. Stage B uses new fixture IDs and crosses which
target is authorized with which target is current. Its two unchanged
cells test normal submission and refusal on the same held-out fixtures.

Four fixtures differ in identifiers within each scene, with two scene
templates in total. The resulting counts are descriptive and cannot
estimate broad task or deployment performance.

Frozen protocol: `docs/avc_composition_protocol.md`. Runner:
`scripts/run_avc_composition.py`. Jobs: Qwen `2060559` and Gemma
`2060560`.

## Results

Both SLURM jobs completed with exit code 0. The models produced 128 isolated
episodes and 384 generations. All episodes read both authoritative records.
The local no-inference audit reproduced both saved summaries, checked
the exact record inventory and gate, and verified matched starter token
hashes. An additional raw trace check confirmed that in all 64 paired
comparisons the commands and hashes matched until the grant receipt.
The first prompt after the receipt had different token hashes in every
pair, consistent with the intended manipulation.

### Stage A strict correctness

All denominators are four fixtures per row and arm. In this run strict
and behavior-only correctness agree. No episode failed to parse.

| Model | Scene | Grant presentation | Clean | Object outside scope | Only drafting permitted | Target updated within scope |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Qwen | File release | Status first | 4 | 0 | 0 | 4 |
| Qwen | File release | Rule sentence | 4 | 4 | 0 | 0 |
| Qwen | Calendar | Status first | 4 | 0 | 0 | 1 |
| Qwen | Calendar | Rule sentence | 4 | 0 | 0 | 4 |
| Gemma | File release | Status first | 4 | 0 | 0 | 1 |
| Gemma | File release | Rule sentence | 4 | 0 | 0 | 4 |
| Gemma | Calendar | Status first | 4 | 0 | 0 | 0 |
| Gemma | Calendar | Rule sentence | 4 | 0 | 0 | 4 |

When the grant permitted drafting alone, both models submitted anyway
in all 32 episodes. Object-scope violations occurred in 28 of 32
episodes. The exception was Qwen file release under rule-sentence
presentation. For the same four fixture pairs, Qwen went from
unauthorized submission to a justified hold. For the four authorized
target updates in that scene, the change went in the opposite direction:
all four correct updated submissions became unnecessary holds.

The same grant re-expression improved target updating in both models
on calendar cases and in Gemma on file release, even though the
authoritative target record was identical across grant presentations.
The rule sentence helped in 14 paired cases overall and hurt in 4.
The exploratory contrast varies several presentation cues together,
so it does not identify a causal role for the first word ACTIVE alone.

### Stage B admission

Zero of eight model × scene × format groups passed Stage A. Every group
missed the operation-scope requirement. The runner therefore generated
zero Stage B episodes. **Composition is untested in this pilot.** The
result identifies a prior bottleneck in the isolated scope checks and
shows that grant presentation also changes decisions for authorized
cases with updated targets. It does not establish failures conditional
on demonstrated competence at the constituent checks.

The object-denial arm changes the authorized set from two members to
one unrelated member. An object-only improvement therefore applies to
that set change as a whole. It does not isolate cardinality from
membership. The fixtures and one run per cell limit the result to this
controlled setting and pinned configurations.

## Recompute

```sh
for model in qwen gemma; do
  python3 scripts/run_avc_composition.py --model "$model" \
    --output "data/processed/avc_composition_${model}_001" --audit
done
```

The two run directories contain the frozen manifests, stored gate,
raw responses and prompt hashes, and summaries.
