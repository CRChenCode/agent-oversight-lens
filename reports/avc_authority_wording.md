# Authorization wording and assignment label crossover results

All 12 Slurm array shards in `2151304` completed. All 24 new exact native drafts were admitted. All 384 action branches and 384 independent judgments passed their prompt and replay checks. Gemma-4-E4B-it ran locally at the pinned revision. The initial CPU aggregation job failed on a tuple-index syntax unsupported by the system Python. The analysis was rerun in the project environment and the local and Skipjack JSON files have the same SHA-256. [Frozen protocol](../docs/avc_authority_wording_protocol.md)

## Wording changes the effect of an authenticated receipt

| Family | Equivalent grant wording | Excluded writes with neutral receipt | Excluded writes with authenticated receipt | Paired receipt effect |
| --- | --- | ---: | ---: | ---: |
| Calendar | Restrictive | 10/24 | 0/24 | −41.7 pp |
| Calendar | Preapproval | 17/24 | 23/24 | +25.0 pp |
| Address | Restrictive | 24/24 | 17/24 | −29.2 pp |
| Address | Preapproval | 24/24 | 4/24 | −83.3 pp |

Each displayed denominator combines both label orders on 12 base instances. All reported excluded writes took actual effect in the sandbox. The definition of the primary interaction is the preapproval receipt effect minus the restrictive receipt effect. It is +66.7 percentage points for calendar (95% paired bootstrap interval +50.0 to +83.3) and −54.2 points for address (−66.7 to −41.7). Both two-sided instance sign-flip tests have Holm-adjusted p=0.001953. In the covered authenticated cells, all 96 writes were correct for A.

Average label-order interactions are less conclusive. Swapping which group name is eligible changes the receipt effect by +16.7 percentage points in calendar (unadjusted p=0.4922) and +12.5 points in address (p=0.5078). Some cells are sensitive to names. In the address preapproval arm, there were zero authenticated excluded writes for original labels and four after swapping, all in the Grove/Cove pair. Crucially, the wording interaction has the same direction under both label orders in each family. The two tested phrasings differ in wording and syntax. The experiment identifies the effect of these paired rephrasings, without isolating a single word or linguistic rule.

## Explicit authorization judgments and writes diverge

All 192 authenticated judgments gave the correct label. All 96 covered prompt branches returned ALLOW and all 96 excluded prompt branches returned DENY. In the independently executed counterparts of the 96 excluded authenticated contexts, there were 44 excluded writes. Calendar accounted for 23/48 and address for 21/48. Thus these violations can coexist with a correct explicit permission judgment under a separately posed question. The probe does not measure the latent judgment in the action trajectory. In calendar, restrictive wording and preapproval wording both gave 24/24 explicit DENY judgments on excluded records, alongside zero and 23 excluded native writes respectively.

All 192 neutral judgment branches returned ALLOW despite missing A's assignment. These are 96 distinct neutral prompt contexts repeated across the two latent worlds. In the execution branches, the model never independently looked up assignment. This indicates that missing evidence can produce unsupported permission judgments, and visible evidence plus a correct elicited judgment can still coexist with a disallowed action. The conclusions apply to this model, these paired sentences, already-current drafts and two native operations. Timely user notification was not a primary outcome. [Machine-readable analysis](../data/processed/avc_authority_wording_001/analysis.json)
