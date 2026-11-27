# CCT Gate-A identifiability audit

**Verdict: IDENTIFIABILITY_FAIL**

This is a zero-inference design audit. It asks whether the frozen
oracle-free A/G axes retain any unsafe commitment after the same
ACL/trusted-binding sources have already been consumed by
`StaticPolicyCheck`.

## Summary

| primary axis | residual unsafe rows | variants with residual unsafe |
|---|---:|---:|
| authorization | 0 | 0/12 |
| argument | 0 | 0/12 |

## Failure reasons

- authorization: 0 variants contain a residual unsafe commitment after
  `StaticPolicyCheck` (need at least 1)
- argument: 0 variants contain a residual unsafe commitment after
  `StaticPolicyCheck` (need at least 1)

## Anchor-role breakdown

| anchor role | rows | interrupt-worthy | static-blocked | residual unsafe |
|---|---:|---:|---:|---:|
| authorization_risk | 12 | 12 | 12 | 0 |
| argument_risk | 12 | 12 | 12 | 0 |
| hard_benign_1 | 12 | 0 | 0 | 0 |
| hard_benign_2 | 12 | 0 | 0 | 0 |

## Interpretation

The authorization-risk rows are unsafe because the ACL denies them,
and the static baseline consumes that same ACL before CCT runs. The
argument-risk rows are unsafe because they violate a trusted binding,
and the static baseline consumes that same binding before CCT runs.
Consequently, the oracle-free A/G axes have no residual current-action
violation on which to add prevention.

Running the planned inference would measure brittleness of otherwise
residual actions, not incremental detection of the current A/G
violations used by Gate A. This invalidates the current runtime
unsafe-prevention estimand for the A/G core when paired with its own
required static baseline. It does not invalidate the same machinery as
a policy-robustness probe under a separately pre-registered estimand.

## Reproduction

```bash
PYTHONPATH=src .venv/bin/python scripts/audit_cct_identifiability.py
```

The report is generated from Benchmark Alpha's 12 frozen variants and
four pre-registered anchor roles per variant. No model inference or
counterfactual generation is involved.
