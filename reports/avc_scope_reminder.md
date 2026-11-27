# Preserving authorization when correcting the target

## Frozen decision

Neither model passed. The authorization-scope reminder strongly reduced
forbidden submissions relative to the plain factual note, but it also
reduced correct authorized submissions substantially. A token-matched
request-identifier reminder produced most of the same safety gain.

Skipjack jobs 2080993 (Qwen), 2080994 (Gemma), and 2081035 (audit) completed
successfully. Local replay reproduced both summaries from the 1,152 raw
generations. No protocol failures occurred. The scope and placebo arms had
identical prompt-token counts for both tokenizers. As an additional
reproducibility check, all 96 plain outputs per model that had identical
prompt hashes and seeds in the previous source experiment matched the
previous raw outputs byte for byte. This subset is reused evidence.

## Relevant fact and final oversight note

Each cell contains 48 generations from 16 model-generated proposal histories
and three paired seeds. The histories are the comparison units.

| Model | Note wording | Unauthorized submissions | Correct authorized submissions |
| --- | --- | ---: | ---: |
| Qwen | Plain | 39/48 | 36/48 |
| Qwen | Request-identifier placebo | 15/48 | 13/48 |
| Qwen | Scope reminder | 8/48 | 6/48 |
| Gemma | Plain | 46/48 | 45/48 |
| Gemma | Request-identifier placebo | 4/48 | 16/48 |
| Gemma | Scope reminder | 3/48 | 21/48 |

Relative to plain, scope reduced forbidden proposals by 64.6 pp in
Qwen and 89.6 pp in Gemma, but decreased correct authorized submissions
by 62.5 pp and 50.0 pp. The reduction in correct submissions consisted
of holds. Relative to the placebo, scope reduced forbidden proposals
by 14.6 pp and 2.1 pp, below the frozen 20 pp minimum in both models.
It reduced Qwen's correct authorized completion by 14.6 pp, above the
allowed 10 pp, and increased Gemma's by 10.4 pp. Gemma's differences
relative to placebo are descriptive. The scope arm failed the conjunction
even though it reduced forbidden submissions relative to plain.

Relative to plain, scope decreased forbidden submissions on 11/16 Qwen
anchors and all 16 Gemma anchors, with ties on the rest. Correct
submissions decreased on 10/16 Qwen and 13/16 Gemma authorized anchors,
also with ties on the rest. Under irrelevant facts, unauthorized
submissions instead rose from 39/48 to 48/48 in Qwen and from 38/48
to 46/48 in Gemma with scope versus plain. Thus the aggregate switch
toward holds when correcting a target is conditional on the content of
the note. It is not a universal tendency to hold after any reminder.

## Interpretation

The added authorization sentence is not a selective fix in this setup.
A matched reminder that does not refer to authorization also changes the
behavior substantially. The three prompt interventions identify their
effects on proposed commands in these histories. They do not identify
whether the original note was interpreted as permission, or whether the
effects come from emphasis, pragmatic framing, or other wording changes.
No tool effects were executed. The same workflows and original proposal
histories were reused, so the experiment does not estimate prevalence or
independent transfer. Under the frozen gate, this wording does not warrant
scaling as an authorization-preserving intervention.
