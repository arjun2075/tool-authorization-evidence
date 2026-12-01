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
