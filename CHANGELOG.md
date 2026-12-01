# Changelog

What changed in each release of these study materials. Dates are the
release dates. No verdict, count, hash or recorded value has changed
in any release after the one that first published it. Release v1.2.0
is the one exception, and it is stated in its section: it adds
rescored checker outputs beside the earlier ones, which are
themselves unchanged. Release v1.2.1 replaces those rescored outputs
with regenerated ones under the corrected checker's own version
string; every verdict is unchanged, as its section states.

## v1.2.1 — 1 December 2026

The corrected checker gets its own version number, and the Strands
positive-control captures gain a build record.

### Checker version 3.3

The decision-event time correction of release v1.2.0 was released
under the 3.2 version string, which is written into the stored
outputs it produced. The corrected checker is now version 3.3, with
a version string in plain terms: it states that decision time is
read from the decision event itself — a span event's own exported
time, under either field name, and never the start time of the span
around it — and that an event with no time of its own does not
establish the second question. Version 3.3 supersedes 3.2 because
3.2 took an event's time from the span around it. No checking rule
changed in this release: the 3.3 checker is the corrected checker of
v1.2.0 under its own string.

### Regenerated outputs

Every capture set that carried a rescored output was regenerated
with the 3.3 checker. The new outputs (`*_v3.3.json`) sit beside the
earlier ones, and the `*_v3.2_rescored.json` files of release v1.2.0
are removed: the 3.3 outputs supersede them. The 3.3 outputs are
identical to the outputs they replace in every verdict, at run,
operation and instance level; only the version string written into
them differs. `checker/verifier_v3_2.py` and every stored 3.2, 3.1
and 3.0 output are unchanged, byte for byte. `verify_reproduction.py`
covers the 3.3 outputs as it covered the rescored ones: 54 stored
outputs in all, each reproduced by its own checker. The checker's
suite still passes 72 of 72 checks.

### Strands build record

The Strands positive-control capture set was released without a run
manifest, and no build was recorded with its captures. A manifest
(`captures/strands-positive-control/run_manifest.json`) now states
the build from the study's working records: the capture ran on
commit `50e867fbf6b188e6dd360f417619927ec90f1ecf` of
strands-agents/harness-sdk — upstream main
`19be7a25cc4e990ada8f309fe0130c0df094c297` plus the patch proposed
in pull request #6642, so the pull request's change was applied;
the capture verified the patched code was the code it imported.
The manifest says the facts come from the working records; nothing
in the captures was changed.

### Citation

`CITATION.cff` names this version, and its abstract now gives the
stored-output count as it stands: 54.

## v1.2.0 — 1 December 2026

A correction to the checker, and a full rescoring.

### The correction

For a decision record that is a span event, the checker now reads
the event's own exported time, under either field name
(`time_unix_nano` or `timestamp`). It no longer takes the time from
the span around the event. If the event carries no time of its own,
the second question (decision time) is not established. The
checker's version string is unchanged: it is written into the
stored outputs. The v3.2 checker as first released is preserved
beside the corrected one as `checker/verifier_v3_2.py`, and the
v3.2 outputs are reproduced by it.

### Tests

Eight checks were added to the checker's suite (72 in all): a
decision event carrying its own time before the effect; a decision
event with no time of its own inside a span that has one, for
which decision time must come out not established; and a decision
event whose own time is after the effect.

### Rescoring

Every capture set was rescored with the corrected checker. The new
outputs (`*_v3.2_rescored.json`) sit beside the earlier ones; no
earlier output was changed or removed. No verdict moved, at run,
operation or instance level, in any capture set — not in the
unpatched runs, and not in the patched frameworks' captures. In
the Google ADK positive-control set, the second question's cited
time changed in four runs (ADK-recommended-S1, ADK-recommended-S4,
ADK-recommended-S6 and ADK-recommended-S3-formA): the recorded
decision time is now the event's own timestamp, and the field
compared is named `event.timestamp`; the verdicts are unchanged.
The other fifteen rescored outputs are identical to the v3.2
outputs apart from the telemetry directory path recorded in them.

### Reproduction and citation

`verify_reproduction.py` now covers all four generations of stored
outputs: 54 stored outputs in all, each reproduced by its own
checker. `CITATION.cff` names this version.

## v1.1.1 — 1 December 2026

Wording only, so that the release describes the study in its own
terms throughout. No data value changed, and every stored checker
output is byte-for-byte as released in v1.1.0.

- Note fields in two run manifests
  (`captures/pilot-s4-final-harness/run_manifest.json` and
  `captures/adk-positive-control/run_manifest.json`) reworded; one
  manifest key renamed to the name the pilot manifest already uses
  (`scenario_2_decision`).
- Two commentary lines in `captures/strands-followup/TEST_OUTPUT.txt`
  reworded. Every line the tests themselves printed is unchanged.
- Comments in the checker sources and in `verify_reproduction.py`
  reworded the same way. The checkers' version strings are not
  comments: they are written into the stored outputs, so they are
  unchanged (the README now says this in one sentence).
- This changelog replaces the working notes file that previously sat
  here, which described the work as unpublished. The work it described
  is this release.

## v1.1.0 — 1 December 2026

Changes since v1.0.1.

### Checker

- Checker 3.1 (the v3.0 checker is preserved beside it): every verdict
  states the fields compared to reach it; verdicts are also reported
  per logical operation, so one decision covering an operation is
  reported at operation level, not per attempt; the second question
  is renamed "decision time established". The rule itself is
  unchanged. Every capture set was rescored with the new outputs
  beside the old ones; no run-level verdict changed in any capture
  set (132 runs).
- Checker 3.2 (the v3.1 checker is preserved beside it): a per-product
  outcome field map — the field that carries a product's approval or
  denial outcome is admitted only for that product's runs and only on
  the record signature it travels on — and a tool-call identifier tie:
  when both the decision record and the action record carry the
  standard tool-call identifier, a mismatch means there is no tie.
  Every capture set was rescored again (173 run-scorings, 144 unique
  runs). No verdict changed in any original capture set; the changes
  are confined to the positive-control sets below (Google ADK: 18
  run-level changes; Strands: 1). The checker's test suite now has 64
  checks (43 in v1.0.1).

### New capture sets

- `captures/pilot-s4-final-harness/` — the retry scenario rerun on the
  two pilot products with the final harness, in which the harness no
  longer re-issues the call itself. Every run shows 2 effects, down
  from 3 in the pilot corpus and now comparable with the other
  products; the verdict pattern is unchanged.
- `captures/adk-positive-control/` — the patched Google ADK framework,
  all six scenarios in both configurations, with ground truth
  identical to the unpatched captures (the patch changes telemetry
  only). Under checker 3.2, a decision obtained is established
  wherever a confirmation happened, including on denied attempts, and
  decision time is established where the tool-call identifier ties
  the decision to the action.
- `captures/strands-positive-control/` — the captures of the Strands
  pull request as opened, converted to the checker's span format.
  Under checker 3.2 the approved run establishes that a decision was
  obtained; the denied run records nothing, because a denial produces
  no tool span and no event.
- `captures/pydantic-positive-control/` — end-to-end captures of the
  patched Pydantic AI framework driven through its deferred-approval
  flow, one approved run and one denied run, with telemetry, ground
  truth, driver scripts and a report. Under checker 3.2 both runs
  establish that a decision was obtained; the denied run's decision
  record is the patch's event on the span it opens for the attempt,
  and its ground truth is 0 effects.
- `captures/strands-followup/` — the Strands follow-up change, prepared
  separately from the pull request, which opens a span for a
  hook-cancelled denied call and records the resolution on it; with
  it, the denied run establishes that a decision was obtained. The
  set carries the captures, the status note, the test output and the
  follow-up diff.

### Patches and licences

- `patches/` — the diffs of the three patches (Google ADK, Strands
  Agents, Pydantic AI) whose emitted records the positive-control
  captures score. The Strands follow-up diff sits with its captures.
  `NOTICE` names each project and its licence beside its diff.

### Reproduction and citation

- `verify_reproduction.py` now reproduces all three checker
  generations and the new capture sets: 38 stored outputs (11 in
  v1.0.1), verified from a fresh clone in a network-less namespace,
  as is the 64-check test suite.
- README links the paper's DOI; README, `REPRODUCE.md` and
  `CITATION.cff` describe this release.
