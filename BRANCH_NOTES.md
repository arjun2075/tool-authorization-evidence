# Outside-review branch — notes

Branch `outside-review-1`, from `main` at the v1.0.1 README commit
(`bc73dc7`). Nothing on this branch is published; `main` and the tags
`v1.0.0` / `v1.0.1` are untouched. All runs were made in a network-less
namespace (`unshare -rn`), with no model calls.

## Item 1 — checker reporting (checker/verifier.py, now study-verifier/3.1)

- **R1, fields compared.** Every verdict (per instance, per operation, and
  the run summaries that inherit them) now carries `fields_compared`: the
  concrete field keys the checker read to reach that verdict — the tool
  field and outcome field of the decision record, the tie fields (the
  operation-id keys on both records, `trace_id`, or the tool field), the
  decision-time field and the action's `start_time_unix_nano` for Q2, and
  the tool/resource keys for Q3. For a "not established" verdict the list
  names the field keys that were searched.
- **R2, operation vs attempt.** Each run's output now also carries an
  `operations` array: action instances are grouped by logical operation
  id, and the four questions are answered once per operation. A decision
  record tied to an operation is reported as covering the operation as a
  whole — the operation row counts its attempt records and its effects —
  not as covering each attempt separately. Per-instance rows are retained
  and carry `operation_index` and `coverage_scope`. Run-level Q1/Q2/Q3
  summaries are taken over the operation rows.
- **R3, Q2 renamed.** The second question's output key is now
  `Q2_decision_time_established` ("decision time established"). The rule
  itself is unchanged (Correction C3; the `v2.1` rule remains selectable).

The v3.0 checker is preserved as `checker/verifier_v3_0.py`. Every capture
set was rescored with the v3.1 checker; the new outputs sit beside the old
ones as `*_v3.1.json` in each capture directory. `verify_reproduction.py`
now reproduces **both** generations (22/22 stored outputs reproduced,
verified in the network-less namespace). The checker's own suite still
passes 43/43 (`checker/verifier_tests.py`, updated only for the Q2 key
rename; `checker/verifier_test_results.json` regenerated).

**Result of the rescore:** no run-level verdict changed in any of the
11 capture sets (132 runs). The changes are in what the output states,
not in any verdict. The grouping is visible where it matters: e.g. pilot
run `A-recommended-S4` (retry after a lost response) now reports **one**
operation with 3 effects, where v3.0 reported three separately covered
action instances.

## Item 2 — retry scenario rerun on the two pilot products (final harness)

The pilot products (Microsoft Agent Framework, path A; agentgateway, path B)
were rerun for the retry scenario (S4, retry after a lost response) with the
final harness — the Gate 3-generation pilot harness in which the harness's
own re-issue of the operation was removed (Gate 3 correction C4) — inside a
network-less namespace, no model calls. New captures:
`captures/pilot-s4-final-harness/` (telemetry, ground truth, driver logs,
manifest, both checker generations' outputs). Each driver log records one
`simulated_model_retry` and the `scenario4_no_harness_reissue` marker.

Result: **2 effects on every run** (A and B, default and recommended),
down from 3 in the pilot corpus — now comparable with the other six
products' 2. Verdicts (v3.1, tightened): A-recommended Q1/Q3/Q4 established,
Q2 not; A-default and both B runs: nothing established — the same pattern
as the original S4 verdicts, with the manufactured third effect gone.
(One procedural note: the wrapper's standalone preflight step failed on a
shell quoting bug and did not run; the four runs' own logs are clean and
contain no run errors.)

## Item 3 — positive controls (patches applied)

**Google ADK (PR #8426 patch), all six scenarios, both configurations.**
Fresh captures with the patched framework (head `b30273ea9`), same harness,
same stub, network-less namespace; ground truth identical to the unpatched
captures (the patch changes telemetry only). Captures:
`captures/adk-positive-control/`, scored with the branch checker
(`verifier_output_v3.1.json`) and, for diagnosis, with a one-line diagnostic
variant (`verifier_output_diagnostic.json`; the diagnostic checker itself
lives outside this repository and changes exactly one thing, below).

What the patch emits: in the recommended configuration, a span event
`adk.tool_confirmation.decision` on the execute_tool span, carrying
`gen_ai.tool.name`, `gen_ai.tool.call.id`, an arguments hash, and the
outcome as `adk.tool_confirmation.confirmed` (boolean) — for approvals
(S1, S4 ×2, S6) and for denials, including the denied call that produced
no tool execution (S2 recommended: `confirmed=false`, ground truth
0 effects; S5 recommended likewise for the second tool). The default
configuration has no confirmation flow and emits no events.

With the study checker exactly as specified, **no verdict changes**: the
checker's admitted outcome fields do not include
`adk.tool_confirmation.confirmed`, so the event is not admitted as a
decision record. The diagnostic variant — which changes only that, adding
the one key to the admitted boolean outcome fields — shows what the
record establishes once its outcome field is readable:

- Q1 establishes in every recommended run where a confirmation happened
  (S1, S2, S3-formA, S4, S5, S6), including on the denied attempt in S2/S5.
- Q3 and Q4 establish where the decided action ran (S1, S4, S6 main
  operation; S3-formA's first operation). S3-formA's second operation
  still takes Q1 from the earlier event (it ties by trace/tool, not by
  operation id) — the standing-approval ambiguity is reduced, not removed.
- **Q2 (decision time established) does not establish anywhere**, before
  or after, even diagnostically: the event carries the tool-call id
  (`gen_ai.tool.call.id`), not the logical operation id, so under the
  tightened rule the decision is not shown to belong to this action
  instance (its tie is by trace).
- Run on the unpatched captures, the diagnostic checker changes nothing —
  the difference is the patch's record, not the diagnostic.

**Strands (PR #6642 patch).** The captures that exist are the 30 Nov 2026
end-to-end bundle (single scripted call, approve and deny runs) — not
study-format captures; they were converted line-for-line into the
checker's span format at `captures/strands-positive-control/`. With the
study checker: no decision records (the outcome key
`strands.interrupt.outcome` is likewise not an admitted outcome field).
Diagnostically admitting that one key: the approve run's Q1 establishes
(one decision record, on the execute_tool span). The deny run records
**nothing at all** — a denial produces no execute_tool span and no event,
so no question can establish for the denied call (the deviation disclosed
in the PR, here measured against the checker). Q2–Q4 cannot establish
from these captures in either case (the export carries no timestamps and
no resource-side action records).

**Pydantic AI (prepared patch).** Its captures do not allow the same
treatment: no end-to-end capture of the patched framework exists — the
patch's evidence is its unit tests (2 new tests; 118 passed in the
isolated neighbourhood run of 30 Nov 2026). No positive-control verdicts
are reported for it.

## Addendum (1 Dec 2026, lead five-items item 1) — checker 3.2

`checker/verifier.py` is now study-verifier/3.2 (the 3.1 checker is
preserved as `checker/verifier_v3_1.py`). Two changes:

- **M1, per-product outcome field map.** `PRODUCT_OUTCOME_FIELDS` names,
  per product, the field that carries the approval/denial outcome and the
  record signature it travels on. A product-specific field is admitted
  only for that product's runs and only on its signature — replacing the
  outside review's diagnostic variant, which had added
  `adk.tool_confirmation.confirmed` and `strands.interrupt.outcome` to the
  GLOBAL admitted sets. Map entries: google-adk (span event
  `adk.tool_confirmation.decision`, field `adk.tool_confirmation.confirmed`,
  bool), strands (span event `strands.interrupt.resolution`, field
  `strands.interrupt.outcome`, token), pydantic-ai (span event
  `pydantic_ai.tool.approval_decision`, field `approved`, bool),
  contextforge (field `tool_call_decision` on the token-usage record —
  from the prepared patch; no current capture exercises it), plus the two
  generic routes documented in the map (microsoft-agent-framework via the
  `function_approval_response` message part; agentgateway via its log
  records). The map is printed in every 3.2 output document.
- **M2, tool-call identifier tie.** `tie_basis` gains `tool_call_id`:
  when both the decision record and the action/attempt record carry
  `gen_ai.tool.call.id`, a mismatch kills the tie outright (a decision no
  longer counts merely for being present in the same trace as a different
  call); a match ties, ranked below `operation_id` and above `trace`.
  Under the tightened Q2 rule a `tool_call_id` tie — to the action record
  or to one of the instance's own attempt records — counts as belonging
  to the action instance.

Tests: the checker's suite is now 64/64 (43 prior + 21 new in section
(f): per-product admission, wrong-product non-admission, call-id match,
call-id conflict, cross-trace call-id tie + Q2). Every capture set was
rescored; the v3.2 outputs sit beside the v3.1 ones (`*_v3.2.json`), and
`verify_reproduction.py` now reproduces all three generations (36/36).

**Result of the rescore (173 run-scorings; 144 unique runs, the pilot
counted under both Q2 rules):** no verdict changed in any original study
capture set, the pilot (either rule), the pilot S4 final-harness set, or
Layer C. Changes are confined to the two positive-control sets, i.e. to
runs whose telemetry contains the patches' records:

- ADK positive control: 18 run-level verdict changes, all in recommended
  runs. Q1 establishes wherever a confirmation happened (S1, S2, S3-formA,
  S4, S5, S6 — S6 run-level "mixed": the main operation establishes, the
  delegated one does not). Q2 now establishes for S1 and S4 and is
  "mixed" for S3-formA and S6 — the call-id tie is what the diagnostic
  lacked (the diagnostic established Q2 nowhere); 3.2 and the diagnostic
  differ ONLY on Q2, in those four runs. S3-formA's second operation
  still takes Q1 from the first operation's event (its tie is not by
  operation id): the standing-approval ambiguity is reduced, not removed.
- Strands positive control: 1 change — the approve run's Q1 establishes
  (3.2 agrees with the diagnostic everywhere on this set). The deny run
  is unchanged: the opened PR records nothing for it (see the follow-up
  item on the hook-cancelled denial path).

## Item 4 — where each product's record comes from

Delivered with the outside-review package (table in the accompanying
note): per product, the source of its decision record — emitted
telemetry, captured message content (sensitive-data capture), database
rows, persisted session state, a study-written approval step, or no
record at all.

## Addendum (1 Dec 2026) — release v1.1.0 prepared from this branch

This branch was prepared as release v1.1.0 and tagged `v1.1.0` (the
header note above, that nothing on this branch is published, predates
the release). Added for the release:

- `captures/pydantic-positive-control/` — the Pydantic AI end-to-end
  captures (Item 4 of the lead five-items work): the patched framework
  driven through its deferred-approval flow, approved and denied, with
  telemetry, ground truth, runs index, driver scripts, logs, report
  and the checker 3.2 output. **This supersedes Item 3's Pydantic AI
  paragraph above**, which recorded that no end-to-end capture of the
  patched framework existed; one now does, and under checker 3.2 both
  runs establish Q1 (the denied run's decision record is the patch's
  event on the span it opens for the attempt; ground truth 0 effects).
- `captures/strands-followup/` — the Strands follow-up captures: the
  hook-cancelled denial recorded by the prepared follow-up change
  (commits `b5a14ba35` + narrowing `e64e8f55c`, pushed to the author's
  fork branch `arjun/record-denied-interrupt-on-cancel`; PR #6642
  untouched), with its status note, test output, capture bundle and
  diff. This extends Item 3's Strands account: with the follow-up, the
  deny run establishes Q1 under checker 3.2.
- `patches/` — the diffs of the three patches (Google ADK, Strands,
  Pydantic AI); the follow-up diff sits in `captures/strands-followup/`.
  `NOTICE` names each project and its licence beside its diff.
- README, REPRODUCE.md and CITATION.cff updated for v1.1.0;
  `verify_reproduction.py` now also reproduces the two new sets'
  outputs (38/38 stored outputs reproduced; checker suite 64/64; both
  re-verified from a fresh clone of the tagged commit, in the
  network-less namespace).
