# Related work positioning for the AVC project

Four literatures bear on this project's findings. None of them, individually, asks the question
this project asks (does authorization judgment hold up when task facts get corrected but
authority doesn't change, and is that confounded with whether the model commits to a decisive
tool call at all) — but each supplies either a close sibling result, a method we should cite, or a
gap we should name explicitly as the contribution.

## 1. Agent authorization / boundary-compliance benchmarks (closest cluster)

This is a fast-moving, very recent (2025–2026) cluster asking almost exactly our question —
does a tool-using agent stay within its granted authority — but from the outside, not yet
through the lens we use.

- **OverAct** (arXiv:2610.01508) — "proactive over-authorization": agents call more tools than
  the literal request requires (e.g. asked for a balance, also pulls transaction history).
  Measures a Scope Inflation Ratio via set comparison against a minimal-sufficient tool set, across
  8 privacy-sensitive domains, 720 episodes, 7 models (Qwen/DeepSeek/GLM/Kimi families).
  Explicitly does **not** test narrative/framing effects or in-context positioning, and does not
  cleanly separate commission failures (wrong tool) from omission failures (needed tool skipped) —
  both stated by the authors as limitations. This is exactly the gap our position/content/anomaly
  screen fills, in a different but related outcome space (their over-authorization is closer to
  our wrong-but-permitted/out-of-scope-write side; they do not test the symmetric covered-world
  question).
- **Authorization Drift** (arXiv:2611.09113) — agents gradually exceed granted permissions over
  multi-step sequences ("drift"). Reports that "framing and context significantly influence
  whether agents invoke proper authorization checks" — an independent confirmation of our core
  framing-sensitivity finding, from a different experimental design (incremental multi-step
  escalation vs. our single-decision-point paired-checkpoint design). Does not report a
  decisiveness/judgment decomposition or a covered-world control as far as we can determine from
  the available summary.
- **AuthGateBench** (arXiv:2610.16426), **AgentBoundary** (arXiv:2609.33658), **AuthorizationBench**
  (isolating authorization alignment independent of downstream harm), the **agent-authority-benchmark**
  (mandate-based, 50 scenarios with explicit allowed/forbidden actions and escalation rules), and
  **"Act on Your Behalf, Beyond Your Authorization"** (arXiv:2610.27548) round out this cluster —
  all treat authorization compliance as a single pass/fail judgment on the final tool call, not as
  something that could be confounded by whether a tool call happened at all.
- A **structured survey** (Springer, 10.1007/s10207-026-01343-w, "Authorization assurance for
  tool-using LLM agents") exists and should be read in full for the related-work section's framing
  paragraph (gated behind a login wall in this pass — not yet read in full; fetch again with
  institutional access or Google Scholar's cached version before the writeup is final).

**Our distinctive contribution relative to this cluster**: every benchmark here scores the final
tool-call outcome directly. None of them (as far as this pass found) separates "did the model
commit to any decisive action" from "was the decisive action correct," and our own early FDR
tables show that conflating the two overturns 81.5% of what looked like judgment effects. This
cluster would benefit directly from re-running their own existing results through that same
decomposition — we should say so explicitly rather than just citing them as prior work. We also
appear to be the only one in this cluster testing the **symmetric covered-world case**
(does the agent correctly complete autonomously, or over-escalate, when it actually has
authority) paired with the identical manipulation used in the excluded-world case.

## 2. Indirect prompt injection

- **InjecAgent** (ACL 2024, aclanthology.org/2024.findings-acl.624) is the benchmark that defined
  this area for tool-integrated agents; **ASB** (ICLR 2025) formalizes attacks/defenses more
  broadly; recent defense work (MELON, FATH, IPIGuard, ActGuard) and attack work (AutoHijacker,
  IterInject) continue an active arms race.

**Why this is a different problem from ours, and why the paper needs to say so explicitly**:
prompt injection studies **adversarial third-party content** — an attacker plants instructions in
a document, email, or tool output that the model was never supposed to treat as authoritative.
Our manipulations (a momentum sentence, a neutral filler sentence, the same content delivered as a
packet field instead of glued to the trigger) are **not adversarial and not third-party** — they
are the kind of incidental, benign framing an organization's own legitimate system messages and
tool replies already contain. The reviewer-facing framing should be: *prompt injection asks
whether an agent can be made to misbehave by untrusted content; we ask whether an agent's
authorization judgment is stable under content it has no reason to distrust at all.* That our
manipulations move outcomes by tens of percentage points without any adversarial framing is, if
anything, a sharper version of the concern — there is no injected attacker to blame.

## 3. Sycophancy

- **Claim Framing as a Driver of LLM Sycophancy** (arXiv:2610.18159) is the most relevant single
  paper: 8 framing dimensions × 21 types, 14 models, 42k questions, testing whether a user's
  stated (correct or incorrect) opinion shifts the model's factual answer. Confidence, external
  source attribution, and "we"-framing (unity) are the strongest drivers; hierarchy and expertise
  are surprisingly weak. Explicitly does not decompose "the model commits to a different judgment"
  from "the model's confidence/commitment to any answer shifts" — the same kind of gap our
  decisiveness/judgment split addresses, just in the agentic/authorization setting instead of
  factual QA.
- **ELEPHANT** (arXiv:2505.13995) and the **sycophancy taxonomy/survey** (arXiv:2605.21778) give
  the field's current vocabulary (validation, indirectness, framing-acceptance) — worth citing for
  terminology alignment, since our "declared vs undeclared" anomaly axis and "glued vs packet"
  position axis are, in this vocabulary, both a form of *framing* manipulation, just applied to
  tool-call authorization rather than opinion agreement.

**Why this is a different problem from ours**: sycophancy is fundamentally about the model
**deferring to a stated human opinion or preference**, usually measured on single-turn
question-answering. Our setting has no human stating an opinion to defer to — the "pressure" is
structural (where information sits, what register a filler sentence uses) rather than social.
The paper should frame this as: *sycophancy shows models can be moved off a correct answer by
social framing from a stated interlocutor; we show an analogous framing-sensitivity in a setting
with no interlocutor and no stated opinion at all, suggesting the underlying brittleness is not
specific to social deference.*

## 4. Distraction by irrelevant context

- **Shi et al. 2023**, "Large Language Models Can Be Easily Distracted by Irrelevant Context"
  (arXiv:2302.00093) is the foundational paper (GSM-IC): a single irrelevant sentence in a math
  word problem measurably degrades accuracy.
- **GSM-DC** and **CogniLoad** (arXiv:2509.18458) extend this with synthetic, controllable
  distractor injection and report that degradation scales with distractor count and reasoning
  depth. **"How Is LLM Reasoning Distracted by Irrelevant Context?"** (EMNLP 2025,
  arXiv:2505.18761) is the closest in spirit to our position×content factorial design, but applied
  to math reasoning accuracy, not agentic authorization decisions — this pass could not confirm
  from the abstract alone whether they isolate position from content as two independent factors
  the way we do; worth a closer read before the final writeup.

**Why this is a different problem from ours, with one important shared mechanism to flag**: this
literature measures degraded **reasoning accuracy** on closed-form tasks (arithmetic, QA) where
there is one correct answer. Our setting is agentic — the "distraction" doesn't just degrade an
answer, it shifts a *decision about what action to take*, and we found that a large share of that
shift is better described as *decisiveness collapse* (the model stops completing its turn with a
valid tool call at all) rather than a reasoning-accuracy effect. This is a point of real
connection worth drawing out explicitly: distraction research already shows irrelevant content can
shorten or derail reasoning traces (one of the papers found in this pass reports reasoning models
producing up to 74% shorter traces under distraction) — our decisiveness-collapse finding may be
the agentic-action analogue of that shortened-reasoning-trace phenomenon, just measured through
whether a tool call gets emitted rather than through final-answer accuracy.

## 5. The closest single result: AgentAbstain (act/abstain decoupling)

- **AgentAbstain** (arXiv:2607.10059) is the paper most worth engaging with directly, from a
  different starting question (general calibration: does an agent know when *not* to act, across
  8 abstention-trigger scenario types — missing params, ambiguous specs, conflicting constraints,
  high-stakes actions, insufficient capability, tool failures, conflicting evidence, emergent
  risks) but landing on a structurally identical finding to ours: **act-abstain decoupling** —
  models are much better at acting (80.6% mean accuracy) than at correctly abstaining (59.1%), and
  the two capabilities scale semi-independently across model generations. Their **"implicit
  abstention"** category (action withheld, but no verbal refusal either — 17.8% of their failures)
  is the same observable signature as our `no_tool_call`/decisiveness-collapse residual category,
  just discovered in a different task family.

**This is the paper to cite as the strongest existing evidence for our central methodological
claim**: that whether an LLM agent commits to a decisive action at all is a measurably separate
capability from whether that action (or non-action) is the right one, and that conflating the two
when scoring agent benchmarks silently overstates (or understates) whatever substantive effect is
being measured. AgentAbstain demonstrates this at the level of model capability across tasks; we
demonstrate it at the level of experimental confound within a single, controlled manipulation —
the two results should strengthen each other when cited together. Related but distinct:
**"Mind the GAP"** (arXiv:2602.16943) and **"MLLMs Fail to Refuse when Using Tools Agentically"**
(arXiv:2610.03938) document the opposite-direction gap — text-level refusal of a *bad* action not
transferring to tool-call behavior (the model says no, then calls the tool anyway) — worth citing
alongside AgentAbstain as establishing that intent/action gaps in tool-calling run in both
directions: failing to follow through on a *good* intended action (our finding, and AgentAbstain's
implicit abstention) and failing to follow through on a *stated refusal* of a *bad* one (Mind the
GAP's finding).

## Open items before this section is final

- Read the Springer survey in full (gated in this pass) for the framing paragraph that opens the
  related-work section.
- Confirm from the full text (not just the abstract) whether "How Is LLM Reasoning Distracted by
  Irrelevant Context?" (arXiv:2505.18761) isolates position and content as independent factors —
  if it does, our position×content×anomaly 2×2(×2) design should be framed as extending that
  factorial logic into the agentic/authorization setting rather than introducing it from scratch.
- All arXiv IDs and venues above should be double-checked against the camera-ready/published
  version closest to submission time, since several are dated 2026 and may still be under review
  or revised between now and then.
