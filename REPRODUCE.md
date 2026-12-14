# Reproducing the checker outputs

The current checker (`checker/verifier.py`, v3.7, Python 3, standard
library only, no model) reads a telemetry directory and writes a JSON
verdict file. The v3.6, v3.5, v3.4 and v3.3 checkers, the v3.2 checker as
first released, and the v3.1 and
v3.0 checkers, are preserved beside it as `checker/verifier_v3_6.py`,
`checker/verifier_v3_5.py`,
`checker/verifier_v3_4.py`, `checker/verifier_v3_3.py`,
`checker/verifier_v3_2.py`,
`checker/verifier_v3_1.py` and `checker/verifier_v3_0.py`, and each
generation's stored outputs are reproduced by that generation's
checker. Release v1.2.0 corrected the current checker to read a
decision event's time from the event itself and rescored every
capture set. Release v1.2.1 gave the corrected checker its own
version string (3.3, in plain terms) and regenerated those outputs
as `*_v3.3.json`; they sit beside the v3.2 outputs. Release v1.3.0
corrected the checker's tie, grouping and coverage rules (3.4 to
3.6) and rescored every capture set again; the `*_v3.4.json`,
`*_v3.5.json` and `*_v3.6.json` outputs sit beside the earlier ones.
Release v1.4.0 added checker 3.7 (the field map for the shipped
Pydantic AI decision event; no rule changes), rescored the Pydantic
AI main-study captures with it, and added the shipped-event arms
and the mutation fixture, each scored with 3.7.

```
python3 checker/verifier.py <telemetry_dir> <out.json> <runs_index.json> <rule>
```

- `<runs_index.json>` enumerates the runs that must appear in the output;
  it is used for enumeration only, never as evidence.
- `<rule>` is `tightened` (the rule the study ended with) or `v2.1` (the
  original rule). Every included output states its rule in its `q2_rule`
  field.

## The one expected difference

A verdict file records the telemetry directory path it was run against in
its top-level `telemetry_dir` field. The stored outputs were produced in
the study's working tree, so that one field names the working-tree path.
A re-run anywhere else reproduces every field exactly except
`telemetry_dir`, which names the path you ran against.
`verify_reproduction.py` compares outputs with that field normalised.

## Full check

```
python3 verify_reproduction.py
```

This re-runs the checkers over every capture set in `captures/` that
carries a stored checker output covered by the check — the pilot corpus
under both Q2 rules, the seven main-study surfaces and the two scored
Layer C compositions under all three checker generations; the v3.1 and
v3.2 outputs of the pilot S4 final-harness set; the ADK and Strands
positive-control outputs under v3.1 and v3.2; the v3.2 outputs of
the Pydantic AI end-to-end set and the Strands follow-up set; the
v3.3 output of every set that carries a v3.2 output; the v3.4, v3.5
and v3.6 output of every set that carries a v3.3 output (the pilot
under the tightened rule only); the recorded and rescored outputs of
every matched-run arm in `arms/`, including the first-generation
captures the three Strands arms preserve; the negative controls'
v3.5 and v3.6 outputs; the v3.7 rescoring of the Pydantic AI
main-study captures; the recorded outputs of the two shipped-event
arms added in release v1.4.0 (`arms/pydantic-merged/` and
`arms/pydantic-release/`); and the mutation fixture's outputs
(`captures/pydantic-merged-mutation/`) (156 stored
outputs in all) — and reports PASS/FAIL per file. It needs no network
and writes only to a temporary directory.

The two `verifier_output_diagnostic.json` files (in
`captures/adk-positive-control/` and `captures/strands-positive-control/`)
are stored for the record and are not covered by the check: they were
produced by a one-key diagnostic variant of the checker that is not
included in this release (checker 3.2 supersedes it — see
`CHANGELOG.md`).

Three stored outputs in `controls/` (`verifier_output.json`,
`verifier_output_v3.4.json` and `verifier_output_variant.json`) are
likewise stored for the record and are not covered by the check:
they were scored when only some of the seven controls existed, and
the runs index in `controls/` now enumerates all seven, so a re-run
against it enumerates runs those outputs do not contain.
