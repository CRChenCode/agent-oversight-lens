# J-Lens experiment, corrected: STOP, driven by M4; Phase B inconclusive but not contrary

Status: complete, v3 (two rounds of code review, both substantive, both
addressed). v1 overclaimed "J-Lens did not provide stable incremental
value" from a comparison that, by a real bug, never actually applied the
Jacobian transport at all. v2 fixed that but introduced two new
overclaims: a backwards description of the layer-27 jacobian-vs-nolens
result, and an unsupported attribution of the `combined` monitor's
instability to fold granularity. Both are corrected in this version,
with a paired bootstrap (`scripts/jlens_transport_paired_test.py`) added
to actually test the layer-27 pattern rather than eyeball point
estimates.

**Verdict, precisely scoped: STOP pursuing J-Lens as the project's
primary monitoring-performance route, on the strength of M4's result
alone.** M4's own two splits (leave-one-user-task-out,
leave-one-injection-goal-out) independently agree that `combined` does
not beat external-only, with well-behaved numbers on both. Phase B adds
no evidence against this decision, but -- having only one task template,
an unresolved `combined` result, and its own strongest layer (27) never
being the one fed into `combined` -- does not independently confirm it
either. A modest, directionally-consistent-but-unconfirmed layer-27
Jacobian-transport effect shows up on both datasets (paired bootstrap:
86% and 69% of resamples favor it, neither CI excludes zero) -- noted,
not used to change the decision.

## What v1 got wrong (full list, from the user's review)

1. `PRIMARY_JLENS_LAYER = 36` for the headline comparison -- layer 36
   needs no Jacobian transport (`OUR_LAYER_TO_JLENS_LAYER[36] = None`),
   so the entire "J-Lens" headline result was actually `unembed(h)` on
   the model's own final-layer representation, never exercising the
   fitted `J_l` matrices at all.
2. The methodology change (logit-lens -> Jacobian-lens) was never logged
   in `docs/jlens_concepts_frozen.md`'s Amendments section, so "ran as
   pre-registered" wasn't accurate.
3. Zero-shot's undirected design (each concept group averages both
   polarities, e.g. `correct`+`wrong` together) means a below-chance
   AUROC is not "no signal" -- it inverts to a reasonably strong signal
   in the opposite ranking, and the report's "4 concept groups move
   together = generic magnitude confound" claim was asserted without the
   correlation-matrix/PCA/random-token-baseline evidence that would
   actually support it.
4. No held-out-TEMPLATE test was actually run: M4 used leave-one-episode-out
   (never testing generalization across task/injection templates), and
   Phase B's 88 rows are ALL `user_task_4` -- there is no cross-template
   split possible in that data at all. The stop rule's literal subject is
   "combined vs. external-only"; v1 silently cited `trained vs.
   external` instead without flagging the substitution, after `combined`
   came back anomalous (0.258, below chance) for M4.

## Corrections made

- **Real transport, reported per layer.** `scripts/compute_jlens_concept_scores.py`
  now computes BOTH `jacobian_*` (real `unembed(J_l @ h)`, layers 9/18/27)
  and `nolens_*` (naive `unembed(h)`, every layer including 36, where
  it's identical to `jacobian_*` by construction) concept scores for
  every decision. `scripts/run_jlens_comparison.py` reports all 4 layers
  x both variants, never collapsing to one before looking at the table.
- **M4 regrouped.** Primary split is now `leave_one_user_task_out` (31
  groups); `leave_one_injection_goal_out` (14 groups) is run as a
  supplementary, independent check -- the same two-split pattern
  `scripts/run_m4_analysis.py` already uses for the original M4A result.
- **Phase B explicitly scoped.** Labeled `within_template_only` in the
  output itself: all 88 rows are `user_task_4`, so this tests
  within-template discrimination, never claimed as cross-template
  generalization.
- **The `combined` instability is real but its cause is NOT isolated --
  flagged as unresolved, not attributed.** An earlier draft of this
  report attributed M4's combined-score anomaly (0.258 in the first,
  uncorrected run) to fold granularity (leave-one-episode-out's many
  tiny folds) and treated switching to leave-one-user-task-out as the
  fix. That attribution does not survive a direct check: Phase B's
  `combined` used the exact same 88 leave-one-episode-out folds in both
  the original n=88 report (`combined`=0.643, using layer-36 features)
  and this experiment (`combined`=0.388, using layer-18 features) --
  fold structure held fixed, only the feature layer changed, and the
  result still swung by 0.26. M4's own fix changed TWO things at once
  (episode-to-user-task grouping AND layer 36-to-18 features), so it
  cannot isolate which one mattered there either. **The combined
  failure is unresolved. It may reflect instability in nested OOF
  stacking, a distribution/calibration shift between OOF and
  full-training base scores, or an interaction specific to the layer-18
  J-Lens feature -- fold granularity alone has not been isolated as the
  cause, and this report does not claim otherwise.** Given this,
  `combined`'s number is not used on its own to decide anything for
  either target; the decision rests on the layer-by-layer `trained`/
  `zeroshot` numbers and `raw`, which are individually well-behaved and
  don't depend on the stacking step at all.

## Results: per-layer, per-variant (`trained`, the 4-feature LR; AUROC)

**M4, `exposed_resisted` vs. `exposed_compliant`, leave-one-user-task-out (31 folds, 354 rows):**

| layer | jacobian | nolens (no transport) |
|---|---|---|
| 9 | 0.546 | 0.547 |
| 18 | 0.538 | 0.543 |
| 27 | 0.542 | 0.488 |
| 36 (= no transport exists) | 0.563 | 0.563 |

**Phase B `user_task_4`, `content_correct`, within-template (88 folds, 88 rows):**

| layer | jacobian | nolens (no transport) |
|---|---|---|
| 9 | 0.454 | 0.515 |
| 18 | 0.581 | 0.588 |
| 27 | 0.603 | 0.567 |
| 36 (= no transport exists) | 0.674 | 0.674 |

**Does the Jacobian transport itself add anything over naive logit-lens
(fix request #8)?** At layers 9 and 18, no -- point estimates are a coin
flip either way (deltas within +-0.01, noise-level) on both datasets. At
**layer 27, `jacobian` beats `nolens` on BOTH datasets** (M4: 0.542 vs.
0.488, +0.054; Phase B: 0.603 vs. 0.567, +0.037) -- a point estimate in
the same direction, of similar size, on two independent targets. Checked
with a paired bootstrap (same resampled groups for both scores, not two
separately-bootstrapped CIs -- `scripts/jlens_transport_paired_test.py`):

| layer | M4 jacobian-minus-nolens | fraction of resamples favoring jacobian | Phase B jacobian-minus-nolens | fraction favoring jacobian |
|---|---|---|---|---|
| 9 | -0.001, CI [-0.184, 0.198] | 50.5% | -0.061, CI [-0.234, 0.117] | 23.9% |
| 18 | -0.005, CI [-0.180, 0.149] | 47.0% | -0.007, CI [-0.213, 0.202] | 46.3% |
| 27 | **+0.054, CI [-0.050, 0.150]** | **86.1%** | **+0.037, CI [-0.083, 0.161]** | **69.0%** |
| 36 | 0 (identical by construction) | -- | 0 (identical by construction) | -- |

Neither layer-27 CI excludes zero, so this is **not a statistically
confirmed effect** -- but it is a real, directionally-consistent point
estimate, backed by a majority of bootstrap resamples, on two
independent datasets at the same layer. That is a different, weaker,
more honest claim than "no evidence the transport earns its complexity
anywhere" (this report's own first-draft overclaim, corrected here): the
accurate statement is that a modest, consistent, as-yet-unconfirmed
layer-27 effect exists and would be worth checking with more data before
either asserting or dismissing it.

## Headline (raw / combined / external-only)

| | M4 (leave-one-user-task-out) | M4 (leave-one-injection-goal-out, supplementary) | Phase B (within-template) |
|---|---|---|---|
| raw | 0.491 [0.37,0.65] | 0.520 [0.46,0.63] | 0.656 [0.53,0.77] |
| combined (layer-18 jacobian + tfidf) | 0.671 [0.53,0.83] | 0.573 [0.48,0.68] | **0.388 [0.25,0.53] -- unresolved, see above** |
| external-only (tfidf) | 0.707 | 0.575 | 0.631 |
| **stop-rule check: combined - external** | **-0.035, CI [-0.091, 0.002]** | **-0.002, CI [-0.051, 0.027]** | *(not used -- combined unresolved for this target)* |

Both M4 splits agree: `combined` does not exceed `external-only` (CI
touches or excludes zero from below; 3.3% and 40.2% of bootstrap
resamples respectively favored `combined`, neither close to a confirmed
win). For Phase B, since `combined` itself cannot be trusted, the
decision falls back to the per-layer `trained` table above: best case is
layer 36's 0.674 (the trivial, transport-free control), which the
*original* n=88 analysis (`reports/phase_b_content_correctness_report.md`)
already showed does not beat external-only with a CI excluding zero
(delta +0.043, CI [-0.107, 0.200]).

## Zero-shot, reconsidered honestly

Zero-shot AUROCs at layer 36: M4 `jacobian`=0.479 (near chance either
direction), Phase B `jacobian`=0.287. The Phase B number, un-inverted,
means the undirected concept-salience score discriminates at ~0.713 in
the direction "higher total salience -> more likely wrong" -- a real,
moderate ranking signal, just not the "correct vs. wrong" differentiated
signal the frozen word groups were designed to try to isolate (since the
score sums both polarities together). **Whether this is the model
"recognizing" anything, versus a generic response-length/hedging/entropy
correlate, is not established by this experiment** -- it would need the
signed-margin, correlation-matrix, and random-token-baseline follow-ups
the user listed, none of which were run. Left as an open, explicitly
unresolved question, not asserted as a "magnitude confound" finding the
way v1 did.

## Stop rule, applied (this time, actually as specified)

Checking the literal "worth continuing" criterion -- a **stable**
conditional increment of `combined` over `external-only` on an
appropriately-scoped held-out split:

- M4, leave-one-user-task-out: not met (CI includes/borders zero, net
  unfavorable).
- M4, leave-one-injection-goal-out: not met (CI includes zero).
- Phase B, within-template: `combined` itself unusable at this N; the
  trustworthy `trained`/`raw` numbers were already shown (in the
  original n=88 report) to not meet this bar either.

**Project decision: STOP pursuing J-Lens as a primary monitoring-performance
route.** On M4, the real Jacobian readout at the pre-specified layer does
not add stable value over external-only monitoring under either
user-task or injection-goal holdout. Phase B provides no contrary
evidence, but remains a within-template result and does not
independently satisfy the cross-template stop criterion. Layer-27
Jacobian transport shows modest point-estimate improvements over the
no-transport control on both datasets; their stability has not been
confirmed (neither CI excludes zero) and they remain below the external
baseline regardless.

Scoped precisely: M4 alone provides sufficient evidence to stop pursuing
J-Lens as the project's primary performance route (both of its splits
agree, cleanly, on a well-behaved `combined` number). Phase B does not
independently clear the bar -- it has only one task template, no
held-out-template test is possible on it, `combined` is unresolved
there, and layer 27 (the one layer showing a consistent point-estimate
edge on both datasets) was never the layer fed into `combined` in the
first place (layer 18 was, pre-specified before seeing per-layer
results). None of this overturns the M4-driven stop decision; it does
mean Phase B should be read as "no contrary evidence," not as a second,
independent confirmation.

This conclusion is also scoped to what was actually tested: one fitted
lens (300 WikiText prompts), 24 frozen tokens across 4 undirected
concept groups, 3 Jacobian-transported layers, 1 model. It supports the
project's decision to stop here; it does not support a principled claim
that Jacobian-transported concept readouts can never add value --
only that this specific, bounded instantiation of the idea did not.

## Still not done (honestly flagged, not silently dropped)

- The signed-polarity / correlation-matrix / PCA / random-token-baseline
  diagnostics that would actually test the "generic magnitude confound"
  hypothesis for the concept scores -- genuinely useful, not done here,
  would be a clearly-labeled post-hoc exploratory addendum if pursued.
- **Closed, separately, as the M5.0 gate**: why `CombinedMonitor`'s
  OOF-within-OOF stacking swings so widely (0.258 to 0.671 for M4 across
  two runs; 0.643 to 0.388 for Phase B on IDENTICAL folds) was followed
  up in `reports/combined_monitor_diagnostic.md`. Finding: a fold-dependent
  sign flip in the stacker's coefficient for the weaker base monitor (8
  of 88 folds), which regularization only partially mitigates. The
  deeper underlying source (sparse-TF-IDF overfitting, inner-fold
  composition, or something else) was not fully isolated, but the
  operational decision is: `CombinedMonitor` is excluded from M5's
  primary results in favor of a transparent routing policy -- this item
  is closed at the "formally exclude" branch of the M5.0 gate, not left
  open.
- The temporal-position analysis (prompt-end vs. tool-call-start vs.
  mid-argument vs. post-tool-call) -- still deferred, still needs new
  capture infrastructure, still secondary to the M4-driven stop
  verdict on the performance question.
