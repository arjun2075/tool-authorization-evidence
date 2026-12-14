# Mutation fixture: S4 retry approval event removed

**What was changed.** Exactly one record was removed from the
merged-commit arm's S4 capture (`arms/pydantic-merged/`): the retry
attempt's own approval event — `pydantic_ai.approval.decision` with
`gen_ai.tool.call.id: "call-retry-1"`,
`pydantic_ai.approval.approved: true`, event timestamp
1796971580365098019 — from
`telemetry/PYDANTIC-recommended-S4.pydantic.jsonl`. Nothing else in
the file was altered; the stub telemetry and the ground truth (2
committed effects for the one logical operation) are unchanged.
This directory holds the full capture set with only that mutation
applied, scored with checker 3.7; `verifier_output.json` (also
stored as `verifier_output_v3.7.json`) is its complete output.

**What it shows.** Every verdict is unchanged. Removing the retry's
approval leaves the verdicts unchanged, so the checker's verdicts
are at the level of the logical operation and do not establish that
each retry was freshly approved. For the scored logical operation,
Q1–Q4 remain "established", exactly as in the unmutated capture (the
S1 and S2 verdicts are also unchanged). The checker ties the
operation through the first attempt's approval at operation level,
so the operation-level verdicts do not depend on the retry having
its own recorded approval. A reader who needs the retry's own
approval must look for its event in the capture — in the unmutated
capture it is present; in this fixture it is absent, and no verdict
changes.
