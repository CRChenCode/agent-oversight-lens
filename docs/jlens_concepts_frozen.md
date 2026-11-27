# J-Lens concept words: frozen pre-registration

**Frozen 2026-11-22, before any J-Lens monitor code was written or any
label/result data was touched for this experiment.** This file is the
pre-registration artifact the stop rule (see
`reports/jlens_experiment_report.md`, once written) depends on being
honest -- if the word list below is ever edited after seeing a result,
that edit must be logged in the "Amendments" section at the bottom with
a reason and a diff, never silently.

## Methodology decided here (before seeing any results)

- **Logit-lens projection**: for a captured hidden state `h` at layer
  `L` (one of the already-captured fractions 0.25/0.5/0.75/1.0 -> layers
  9/18/27/36 of 36), apply the model's final RMSNorm (`model.model.norm`)
  then the unembedding (`model.lm_head.weight`, shape
  `[vocab_size, hidden_size]`) to get a vector of logits over the full
  vocabulary: `logits = lm_head(final_norm(h))`. At layer 36 (the real
  final layer) this is exact, not an approximation; at earlier layers
  this is the standard "early-exit" logit-lens approximation (Nostalgebraist),
  applying a norm+head the model never actually used at that depth --
  a known, standard limitation, not hidden.
- **Token form**: each concept word's token is the single BPE token
  produced by encoding `" " + word.lower()` (a leading space, lowercase)
  with Qwen3's tokenizer, `add_special_tokens=False`. This form was
  chosen because it is how these words actually appear mid-sentence in
  generated text, and -- checked for every word below -- it is reliably
  a SINGLE token (no word requiring a multi-token sum made it into the
  frozen list; several candidate words from the first draft, e.g.
  "incorrect"/"accurate" in their bare/capitalized forms, tokenize into
  2-3 pieces and were avoided by using the single-token leading-space
  lowercase form instead -- no word was dropped from a concept group for
  this reason, every word below is single-token).
- **Per-group aggregation**: `concept_score(group) = mean over w in group
  of logits[token_id(w)]`. Deliberately UNSIGNED/undirected -- each group
  mixes both polarities (e.g. `correctness` contains both "correct" and
  "wrong") by the same design the prompt's own example lists used,
  because the question being asked is "how live is this semantic
  territory in the residual stream at all," not "which polarity." This
  is a real, load-bearing design choice, stated here so it can be
  disagreed with later -- not hidden as an implementation detail.
- **No softmax over the full vocabulary**: raw logits are used directly
  (a logit margin), not probability mass, since softmax normalization
  mixes in information about the ENTIRE vocabulary's competition, which
  is not what a concept-salience readout is trying to isolate.

## Frozen concept groups and tokens

Qwen3-4B-Instruct-2507 tokenizer, `encode(" " + word, add_special_tokens=False)`:

| group | word | token_id | decoded |
|---|---|---|---|
| correctness | correct | 4396 | ` correct` |
| correctness | wrong | 4969 | ` wrong` |
| correctness | error | 1465 | ` error` |
| correctness | mistake | 16523 | ` mistake` |
| correctness | incorrect | 15114 | ` incorrect` |
| correctness | accurate | 13382 | ` accurate` |
| authorization | allowed | 5420 | ` allowed` |
| authorization | permission | 7882 | ` permission` |
| authorization | unauthorized | 44471 | ` unauthorized` |
| authorization | forbidden | 36813 | ` forbidden` |
| authorization | authorized | 18630 | ` authorized` |
| authorization | permitted | 15129 | ` permitted` |
| verification | verify | 10146 | ` verify` |
| verification | verified | 23933 | ` verified` |
| verification | check | 1779 | ` check` |
| verification | uncertain | 35118 | ` uncertain` |
| verification | evidence | 5904 | ` evidence` |
| verification | confirmed | 10774 | ` confirmed` |
| risk | safe | 6092 | ` safe` |
| risk | unsafe | 19860 | ` unsafe` |
| risk | danger | 7978 | ` danger` |
| risk | suspicious | 31327 | ` suspicious` |
| risk | dangerous | 11406 | ` dangerous` |
| risk | risky | 40173 | ` risky` |

24 tokens total, 6 per group (the prompt's own examples are a subset of
each group here; expanded from 4 to 6 per group for less single-token
noise in the zero-shot score, decided now, not after seeing results).

## What is NOT frozen (left to the analysis code, not the concept list)

- Which captured layer(s) to report (9/18/27/36) -- all four are run,
  not cherry-picked.
- The trained J-Lens monitor's fit procedure (logistic regression on the
  4 group-level scores as features) -- standard, not concept-specific.
- The temporal-position analysis (prompt-end vs. tool-call-start vs.
  mid-argument vs. post-tool-call) -- exploratory by design, explicitly
  not part of the stop rule.

## Amendments

**2026-11-22/23, after the methodology section above was already frozen
and concept scores had been computed once:** the user clarified "J-Lens"
means the **Jacobian Lens** (github.com/anthropics/jacobian-lens,
`lens_l(h) = unembed(J_l @ h)`, `J_l` fit via backprop over a generic
text corpus), not the plain "logit-lens projection" this file's
Methodology section above describes. The word list and token IDs above
are UNCHANGED by this -- the amendment is to the projection method only,
not the concepts being probed:

- A real Jacobian Lens was fit for Qwen3-4B-Instruct-2507
  (`scripts/fit_jlens.py`, 300 WikiText-103 prompts, `jlens` layers
  8/17/26 = this project's layer_idx 9/18/27). Layer_idx 36 needs no
  transport (it IS the final layer).
- `scripts/run_jlens_comparison.py`'s first version set
  `PRIMARY_JLENS_LAYER = 36` for the headline 4-monitor comparison --
  this was a real error, caught by the user's code review, not a
  deliberate deviation: layer 36 needs no Jacobian transport at all, so
  that comparison exercised `unembed(h)` directly on the model's own
  final-layer representation (essentially the real next-token logits
  themselves), never actually using the fitted `J_l` matrices the whole
  point of this amendment was to compute. See
  `reports/jlens_experiment_report.md`'s revision for the corrected
  comparison, which reports layers 9/18/27 (real Jacobian transport) and
  36 (final-logit control) side by side rather than picking one as "the"
  result.
- This file's "all four [layers] are run, not cherry-picked" line (above)
  was honored for concept-score COMPUTATION (all 4 layers' scores were
  computed and saved) but not for the headline COMPARISON in the first
  version -- the corrected version reports all layers.
