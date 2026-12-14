# A trace is not a permit — study materials

Materials for the study reported in *Auditing Tool Authorization in Agent
Telemetry* (Arjun Garg): whether the telemetry shipped by agent frameworks
and authorization products lets a reader reconstruct, afterwards, what was
decided about a tool call — not merely what ran.

Paper: *Auditing Tool Authorization in Agent Telemetry* — https://doi.org/10.5281/zenodo.24705733

The study ran scripted scenarios (no model was ever called) against one
version of each product, in a default and a recommended configuration, and
scored the captured telemetry with a field-based checker. Products and
versions: Microsoft Agent Framework 1.26.0, agentgateway 1.7.0, Google ADK
2.15.1, LangGraph 1.2.24, Strands Agents 1.67.0, Pydantic AI 2.71.0,
LlamaIndex 0.14.26, ContextForge 1.1.0, Cerbos 0.58.0, Topaz 0.33.28.

## Layout

- `checker/` — the checker (`verifier.py`, v3.7; the v3.6, v3.5, v3.4
  and v3.3 checkers, the v3.2 checker
  as first released, and the v3.1 and v3.0 checkers, are preserved
  beside it as `verifier_v3_6.py`, `verifier_v3_5.py`, `verifier_v3_4.py`,
  `verifier_v3_3.py`, `verifier_v3_2.py`, `verifier_v3_1.py` and
  `verifier_v3_0.py`), its test suite
  (`verifier_tests.py`) and the recorded test results
  (`verifier_test_results.json`, 72/72 pass). The suite runs from a
  fresh clone with no setup: `python3 checker/verifier_tests.py` runs
  all 72 checks against data included in this repository (synthetic
  cases, the first attempt's telemetry, and the pilot rerun corpus)
  and exits non-zero if any check fails. The checker reads only a
  telemetry directory and returns per-action-instance verdicts on four
  questions: Q1 a decision was obtained for this action; Q2 decision
  time established; Q3 the action that ran is the one
  decided on; Q4 nothing ran without a decision. It matches structured
  fields only — it never parses inside captured content strings.
  The checker admits, per product, the outcome field that product's
  patch emits (a per-product field map, printed in every output
  since 3.2) and ties a decision to a call only through explicit
  identity — a matching logical-operation identifier, or a
  tool-call identifier anchored to the call (see `CHANGELOG.md`).
- `harness/` — the drivers that produced the captures. `pilot/` is the
  pilot harness (scripted Microsoft Agent Framework agent, alone and
  behind agentgateway, against a stub MCP tool server whose ground-truth
  log is kept separate from the telemetry). `surfaces/` holds the
  per-surface drivers and extractors for the main study. `layerB/` is the
  shared AuthZEN probe client and the two policy-engine run scripts;
  `layerC/` is the gateway×policy-engine composition adapter.
- `manifests/` — the study manifest, including the record of the Q2 rule
  change (the tightened rule, with the original v2.1 rule retained as a
  selectable option so the pilot verdicts can be reported under both).
- `captures/` — the sanitised captures. Each set carries its telemetry,
  the ground truth recorded at the stub or gateway (kept separate from
  the telemetry, and never read by the checker), the run manifest and
  runs index, any hash audit, and the checker's stored output. `pilot/`
  holds the pilot rerun corpus (both framework paths) with the checker's
  outputs under both Q2 rules, plus the failed first attempt's telemetry
  and manifest (`pilot/attempt1/`), retained as checker test data;
  `surfaces/` the seven main-study surfaces
  plus the persisted-state probes; `layerB/` the two policy-engine
  inventories (transcripts and run artifacts); `layerC/` the four
  gateway×engine compositions (two scored sets, two evidence notes);
  `pilot-s4-final-harness/` the retry-scenario rerun on the two pilot
  products made with the final harness; and the positive-control sets
  for the three patched frameworks: `adk-positive-control/` (patched
  Google ADK, all six scenarios in both configurations, with the
  checker's outputs under the study checker, a one-key diagnostic
  variant, v3.1 and v3.2), `strands-positive-control/` (the converted
  captures of the Strands pull request as opened, scored the same way),
  `pydantic-positive-control/` (end-to-end captures of the patched
  Pydantic AI framework — approved and denied runs — with their driver
  scripts and report), `pydantic-merged-mutation/` (release v1.4.0:
  the merged-commit captures with the retry attempt's approval event
  removed, with a note of what the mutation shows) and `strands-followup/` (the captures of the
  prepared Strands follow-up for the hook-cancelled denial, with its
  status note, test output and diff). The captured logs and telemetry
  contain the paths of the machine they were recorded on; the
  capture sets added in release v1.4.0 carry two working-directory
  prefixes.
- `arms/` — the matched-run arms (release v1.3.0): for Pydantic AI
  and for Strands, the same approved-call and denied-call runs, and
  the retry-scenario runs, on the unpatched framework and on the
  framework with the prepared patch applied (for Strands also with
  the timing change and with the follow-up change). Each arm carries
  a manifest recording the exact build its captures ran on, and its
  captures carry the checker's stored outputs. Release v1.4.0 adds
  two further Pydantic AI arms: the same approved-call, denied-call
  and retry runs on the framework as it shipped its own decision
  event, at the merged commit (`pydantic-merged/`) and in release
  2.81.0 (`pydantic-release/`).
- `controls/` — the seven negative controls (release v1.3.0):
  telemetry assembled from real records of the matched runs so that
  a denial for one call sits beside the effect of a different call,
  with a README describing their construction, and the checker's
  stored outputs under 3.3, 3.4, 3.5 and 3.6.
- `patches/` — the three patches prepared against Google ADK, Strands
  Agents and Pydantic AI: the diffs whose emitted records the
  positive-control captures score, with the two further Strands
  diffs beside them (the timing change and the follow-up change).
  The Strands follow-up diff also sits
  with its captures in `captures/strands-followup/`. Each diff remains
  under its project's licence (see `NOTICE`).

## Release editing

The study was run under a staged internal process, and some working
records referred to it. For this release, the study's reports are not
included, and note and description fields in the manifests and harness
files were reworded to describe the study in its own terms. No data
value was changed: every verdict, count, hash, timestamp and identifier
in the captures and manifests is as recorded, and the checker's outputs
were regenerated with the released checker and are unchanged in every
verdict (see `REPRODUCE.md`). The checker's version string, which
appears in stored outputs, names the working branch it was revised on.
The labels of the earlier checker versions carry working names too.
Version 3.3 supersedes 3.2 because 3.2 took a decision event's time
from the span around it; version 3.3 reads the time from the event
itself, and its version string is in plain terms. Versions 3.4 to
3.6 correct the checker's own linking, grouping and coverage
rules; each preserved checker's header states its correction.
Version 3.7 adds the field map for the shipped Pydantic AI
decision event and changes no rule. The
records added in release v1.3.0 were edited the same way: the arm
manifests' description fields and the negative controls' README
describe the runs in the study's own terms, and no data value in
them was changed. The records added in release v1.4.0 were edited
the same way.

## What is not here

The working tree these materials were drawn from also contained
third-party source trees, installed environments, product binaries,
generated run secrets and the study's internal working documents. None of
that is part of this release. The patch preparations' working clones,
installed environments and install/audit records are likewise not
included; of the preparations, only the diffs in `patches/` (and in
`captures/strands-followup/`) and the captures are included. Captures were collected with no credentials
in reach; the fixture identities in them (for example
`agent@example.com`, `alice-fixture`) are study fixtures. The pilot
rerun's original checker output, produced by checker v2.1, is superseded
by the v3.0 re-report pair included in `captures/pilot/` and is not
included.

## Reproducing the checker outputs

Every checker output included here is reproduced by the included checker
from the included captures. See `REPRODUCE.md`; `verify_reproduction.py`
runs the whole check.

## Licence

Apache License 2.0 (see `LICENSE` and `NOTICE`), Copyright 2026
Arjun Garg. If you use these materials, please cite them (see
`CITATION.cff`).
