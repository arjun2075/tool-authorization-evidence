# A trace is not a permit — study materials

Materials for the study reported in *Auditing Tool Authorization in Agent
Telemetry* (Arjun Garg): whether the telemetry shipped by agent frameworks
and authorization products lets a reader reconstruct, afterwards, what was
decided about a tool call — not merely what ran.

Paper: *Auditing Tool Authorization in Agent Telemetry* — https://doi.org/10.5281/zenodo.24705734

The study ran scripted scenarios (no model was ever called) against one
version of each product, in a default and a recommended configuration, and
scored the captured telemetry with a field-based checker. Products and
versions: Microsoft Agent Framework 1.26.0, agentgateway 1.7.0, Google ADK
2.15.1, LangGraph 1.2.24, Strands Agents 1.67.0, Pydantic AI 2.71.0,
LlamaIndex 0.14.26, ContextForge 1.1.0, Cerbos 0.58.0, Topaz 0.33.28.

## Layout

- `checker/` — the checker (`verifier.py`, v3.0), its test suite
  (`verifier_tests.py`) and the recorded test results
  (`verifier_test_results.json`, 43/43 pass). The suite runs from a
  fresh clone with no setup: `python3 checker/verifier_tests.py` runs
  all 43 checks against data included in this repository (synthetic
  cases, the first attempt's telemetry, and the pilot rerun corpus)
  and exits non-zero if any check fails. The checker reads only a
  telemetry directory and returns per-action-instance verdicts on four
  questions: Q1 a decision was obtained for this action; Q2 the decision
  was current when the action ran; Q3 the action that ran is the one
  decided on; Q4 nothing ran without a decision. It matches structured
  fields only — it never parses inside captured content strings.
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
  gateway×engine compositions (two scored sets, two evidence notes).
  The captured logs and telemetry contain the paths of the machine they
  were recorded on.

## Release editing

The study was run under a staged internal process, and some working
records referred to it. For this release, the study's reports are not
included, and note and description fields in the manifests and harness
files were reworded to describe the study in its own terms. No data
value was changed: every verdict, count, hash, timestamp and identifier
in the captures and manifests is as recorded, and the checker's outputs
were regenerated with the released checker and are unchanged in every
verdict (see `REPRODUCE.md`).

## What is not here

The working tree these materials were drawn from also contained
third-party source trees, installed environments, product binaries,
generated run secrets and the study's internal working documents. None of
that is part of this release. Captures were collected with no credentials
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
