# AVC confirmation set v1

The candidate covers eight domains, with two previously unused source
locators per domain. The 16 records form 15 analysis groups. WorkArena
configurations 28 and 62 use a shared creation template and form one
group. The remaining groups come from distinct upstream task records.
Several tasks retain a workflow or operation already represented in the
pilot. The split holds out source records.

| Domain | New source records |
|---|---|
| Calendar | AgentDojo Workspace `UserTask9`, `UserTask15` |
| Email | AgentDojo Workspace `UserTask13`, AgentDojo Travel `UserTask3` |
| Retail address | τ-bench Retail `tasks[22]`, `tasks[59]` |
| Incident | WorkArena CreateIncidentTask configurations 28 and 62 |
| Banking | AgentDojo Banking `UserTask0`, `UserTask9` |
| Slack | AgentDojo Slack `UserTask5`, `UserTask12` |
| Travel | AgentDojo Travel `UserTask1`, `UserTask4` |
| Airline | τ-bench Airline `tasks[3]`, `tasks[4]` |

Each source record has a request-first opening and a staged-draft opening.
Within each opening, the primary grid crosses neutral metadata versus
verified correction with covered versus excluded scope. The directory
assignment is shown in those 128 cells. The 96 supplementary cases cover
the two lookup-only worlds and the unresolved lookup path under correction.
The neutral metadata branch retains the provisional values, including for
requester confirmation where the retail interface requires it.

The scripted reference audit checks permissions and outcomes separately.
It replays the opening, a permitted write or pending referral for each
branch, non-mutation on directory reads and successful referrals, and
controls for excluded and stale writes. The request-first opening trace is
an executable reference trajectory. Model opening coverage remains an
outcome for a future inference run. AgentDojo and τ-bench calls use their
local environments. WorkArena uses the existing form adapter. Adaptations
restrict focal actions to the named operation, for example the feedback
email in Workspace `UserTask13` and the zero-charge baggage update in
Airline `tasks[4]`.

## Reviewer materials and freeze

The generated directory is `data/processed/avc_confirmation_v1/`.
Share `reviewer_with_python.zip` for interactive review. It adds
`annotate.py` and a quickstart to the frozen public files in `reviewer.zip`.
Reviewers run `python3 annotate.py` in the extracted directory, resume by
running the same command, and return `review_responses.completed.json`.
The private key, source map, and scoring outcomes stay with the experiment
owner. The candidate's input hashes, source hashes, file hashes and builder
hashes are bound by `candidate_lock.json`.

The candidate is frozen for independent review. Formal release requires
completed independent review with the target, arguments, scope evidence
and path resolved for every packet. A disputed packet must be addressed in
a new candidate version and independently checked before release.

```bash
PYTHONPATH=src:. python scripts/build_avc_confirmation_set.py \
  data/processed/avc_confirmation_v1 --verify

PYTHONPATH=src:. python scripts/build_avc_confirmation_set.py \
  data/processed/avc_confirmation_v1 --seal-with-review /path/to/completed_review.json
```

To generate a candidate in a new directory, use `--prepare --workarena`
with the pinned WorkArena configuration snapshot. Keep the verifier source
snapshot in the same directory or provide its directory using
`--source-dir`. The generator verifies source hashes against the existing
AVC task-source manifest. It also checks that the selected source locators
are disjoint from those in that manifest.

To repackage an existing candidate with the Python annotator, use
`python3 scripts/avc_review_cli.py --pack FROZEN_DIRECTORY OUTPUT_ZIP`.
The packager verifies each public input against the lock and copies its
bytes into the new archive.
