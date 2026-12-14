# Changelog

What changed in each release of these study materials. Dates are the
release dates. No verdict, count, hash or recorded value has changed
in any release after the one that first published it. Release v1.2.0
is the one exception, and it is stated in its section: it adds
rescored checker outputs beside the earlier ones, which are
themselves unchanged. Release v1.2.1 replaces those rescored outputs
with regenerated ones under the corrected checker's own version
string; every verdict is unchanged, as its section states.
Release v1.3.0 is a further exception, of a different kind: a
negative control showed that checker 3.3 could tie a decision
record to the effect of a different call, and checkers 3.4 to 3.6
correct the checker's own linking, grouping and coverage rules.
The rescoring under 3.4 to 3.6 changes ten verdict cells in the
previously released outputs, each listed in its section. (Release
v1.4.0 corrects the count given here and in the v1.3.0 section
when they were first published: eight was wrong; the correct
count is ten, five at run level and five at operation level.
No verdict itself changes.) The
earlier outputs are unchanged and remain beside the new ones.

## v1.4.0 — 14 December 2026

Checker 3.7; the captures of the shipped Pydantic AI decision
event, at the merged commit and in release 2.81.0; the baseline
2.71.0 captures rescored with 3.7; and a mutation fixture. This
release also corrects a count in the v1.3.0 sections (see the
note in the introduction above): ten verdict cells changed
between checker 3.3 and 3.6, five at run level and five at
operation level, where the earlier text said eight. No verdict
in any previously released output changes in this release.

### Checker version 3.7

One change from 3.6, stated in the checker's own header: the
per-product outcome field map gains a second entry for Pydantic
AI — the field map for the shipped event
`pydantic_ai.approval.decision`, with outcome attribute
`pydantic_ai.approval.approved`. The entry for the prepared
patch's event is retained unchanged, and no other product entry,
rule or question changes. Checker 3.6 is preserved beside the
current checker as `checker/verifier_v3_6.py`. The checker's
suite still passes 72 of 72 checks.

### The shipped-event arms

Two arms (`arms/pydantic-merged/` and `arms/pydantic-release/`)
hold the same three runs — an approved call (S1), a denied call
(S2) and a retry (S4) — on the framework as it shipped the
decision event: first at the merged commit
`fe15d631e582627c3cfc1f7b61c6d8e25925b5cb`, then in the numbered
release 2.81.0. Each arm's manifest records the exact build.
Under 3.7 both builds give the same verdicts: the approved call
and the retry establish all four questions, and the denied call
establishes the decision alone (Q1).

### Baseline rescored

The main-study Pydantic AI captures (release 2.71.0) were
rescored with checker 3.7; the new output
(`captures/surfaces/pydantic/verifier_output_v3.7.json`) sits
beside the earlier ones. No verdict changes against 3.6 — the
baseline establishes nothing under 3.7 either; the differences
are the verifier string, the product outcome field map and the
fields-compared lists.

### Mutation fixture

`captures/pydantic-merged-mutation/` holds the merged-commit
capture set with exactly one record removed: the retry attempt's
own approval event in the S4 run. Its note states what it shows:
removing the retry's approval leaves the verdicts unchanged, so
the checker's verdicts are at the level of the logical operation
and do not establish that each retry was freshly approved.

### Reproduction and citation

`verify_reproduction.py` now covers the new outputs as it covers
the earlier ones: 156 stored outputs in all, each reproduced by
its own checker. `CITATION.cff` names this version, and its
abstract gives the stored-output count as it now stands.

## v1.3.0 — 4 December 2026

Checker 3.6, with 3.5, 3.4 and 3.3 preserved beside it; seven
negative controls; the matched-run arms for Pydantic AI and
Strands; and two further patches.

### Checker versions 3.4, 3.5 and 3.6

Three corrections to the checker itself, each stated in the
preserved checker's own header. Checker 3.4 ties a decision to an
action or an effect only through explicit identity: a matching
logical-operation identifier, or a tool-call identifier anchored
by the decision event sitting on that call's span, that span's
operation identifier, or span parentage; a gateway's per-request
records carry their call identifier by construction. A shared
trace alone never ties, and where two records give conflicting
values of the same identifier kind the tie fails. Associations
short of identity are reported as weak associations, not used.
Checker 3.5 applies the same identity rule to the grouping of
attempts and effects into a logical operation, and scores Q4 per
effect: every effect must be covered by a tied approval, and an
effect covered by a tied denial contradicts Q4. Checker 3.6
corrects the conflict gate, which under 3.5 excluded every
decision in a run whose attempts legitimately carry different
call identifiers (the retry scenario): the gate now tests
contradiction, not foreignness. Between 3.5 and 3.6 no verdict
changes in any previously scored set. The checker's suite still
passes 72 of 72 checks.

### Negative controls

The seven controls (`controls/`, with their construction README)
are assembled from real records of the matched runs so that a
denial for one call sits beside the effect of a different call —
in one trace, across traces, and with the identifiers removed.
Under 3.3 the two mismatched controls show the fault: the other
call's operation reports Q1 established and Q4 contradicted.
With v3.6, the denial established the first question for its own
call in five controls. In the two controls with identity stripped,
it established no verdict. The 3.3 and 3.4 control outputs were
scored when only some of the controls existed; they are stored for
the record (see
REPRODUCE.md).

### Rescoring

Every previously released capture set was rescored under 3.4,
3.5 and 3.6 under the tightened rule, with the new outputs beside
the earlier ones. Against 3.3, ten verdict cells change, all of
them falls, five at run level and five at operation level: the
run-level verdict falls from established to mixed in five cells
— Q1 and Q3 for the pilot's delegation run
(A-recommended-S6), Q1 for the ADK positive control's S3 Form A
run, and Q1 for each of the two Pydantic AI end-to-end runs — and
Q1 falls from established to not established at operation level
in five cells, in the second presentation in the ADK S3 Form A
run and in operations in each of the two Pydantic AI end-to-end
runs. No other verdict in the previously released sets changes.

### Matched-run arms

The arms (`arms/`) hold, for Pydantic AI and for Strands, the
same approved-call and denied-call runs on the unpatched
framework and on the framework with the prepared patch applied,
each arm with its manifest recording the exact build. Under 3.6
the unpatched arms establish nothing. With the patch, the
Pydantic AI arm's denied run establishes Q1 and its approved run
establishes Q4 (Q1 to Q3 mixed); the Strands arm's approved run
establishes Q1, Q3 and Q4, and its denied run establishes
nothing — a denial the hook consumes by cancelling the tool
creates no span to carry the event. The three Strands arms also
preserve their first run's captures (`captures-step1/`), taken
before the harness exporter wrote each span event's own time;
verdicts under 3.4 are identical across the two generations.

### Timing and follow-up

Two further Strands arms and patches cover the two changes that
followed the first patch. The timing change
(`patches/strands-timing.patch`, arm `strands-pr-timing`)
records the resolution event when the tool span starts instead
of when it ends: in the approved run the event now precedes the
stub's effect, and the run establishes all four questions; the
denied run is unchanged. The follow-up change
(`patches/strands-followup.patch`, arm `strands-pr-followup`)
records the resolution for a hook-cancelled denial when the
cancelled call resolved an interrupt: its denied run establishes
Q1.

### Retry arms

The retry arms (scenario S4, a retry after a lost response;
ground truth in every S4 run is two attempts and two effects of
one logical operation) close the set. Under 3.6 the patched
Pydantic AI arm establishes all four questions at operation
level; the Strands arms with the patch, and with the patch and
the follow-up, establish Q1, Q3 and Q4 but not Q2 — their event
is recorded at span end, and the timing change was not part of
the S4 arms.

### Reproduction and citation

`verify_reproduction.py` now covers the new outputs as it covers
the earlier ones: 149 stored outputs in all, each reproduced by
its own checker. `CITATION.cff` names this version, and its
abstract gives the stored-output count as it now stands.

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
