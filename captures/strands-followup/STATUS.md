# Strands Agents — follow-up status (hook-cancelled denial)

## What this is

A prepared follow-up commit for PR #6642 (strands-agents/harness-sdk):
when a `BeforeToolCallEvent` hook cancels a tool call after answering an
interrupt with a denial, the executor now records a minimal
`execute_tool` span for the cancelled call and emits the
`strands.interrupt.resolution` event on it — closing the deviation the
PR itself discloses (a hook-cancelled denial previously recorded
nothing: no span, no event).

## Conditions and clone (1 Dec 2026)

- Worked from a **fresh clone** of current upstream main
  (`0ad3bd71f9682bfeacc25c6fe41bea48a9c2fff7`, blobless sparse, same
  subtree set as the earlier patch preparation) in a dedicated working
  clone (not included in this release).
  An earlier prep clone was not worked in (two
  exploratory edits made there earlier in the day were reverted; it
  sits clean at `50e867fbf`).
- PR #6642's state was reproduced by applying
  the pull request's diff (`patches/strands.patch` in this release) to
  current main: it applied cleanly,
  4 files, +116/−0, committed locally as `8efc368ea` with the PR's
  original message and author. The follow-up commit stacks on it.
- Installs hash-audited (the study's hash-audit method): every installed
  distribution
  file (176, all except the local editable `strands-agents`) was
  sha256-compared against PyPI's published digest — 176 match, 0
  mismatches. All tests and the capture ran under
  `unshare -rn`, no credentials in the environment, no model calls.

## Change (commit `b5a14ba35`)

`feat(telemetry): record interrupt resolutions for hook-cancelled tool
calls`, author Arjun Garg <arjun2075@gmail.com>, no AI co-author
trailer. 2 files, +83/−7:

- `strands-py/src/strands/tools/executors/_executor.py`:
  - In `_stream`'s cancel branch, when a tracer is present and the
    agent is a standard `Agent`, an `ExecuteToolContext` is built from
    the hook-processed tool use (mirroring the middleware-chain
    construction) and `_record_cancelled_tool_telemetry` records the
    span before `AfterToolCallEvent` runs.
  - `_record_cancelled_tool_telemetry` opens the span through the
    existing `_start_tool_telemetry` (same span name, attributes, and
    tool description/schema handling as an executed call), records the
    tied resolutions, and ends the span with the cancel result. **No
    metrics are recorded** for a cancelled call — the tool did not run.
  - `_trace_interrupt_resolutions` now takes `(agent, tool_use,
    tracer, span)` instead of the context, so both the terminal path
    and the cancel path share it; behaviour on the terminal path is
    unchanged.
  - `_stream_with_trace`'s docstring updated to match.
- `strands-py/tests/strands/tools/executors/test_executor.py`: one new
  test (below).

**Design check against the recorded design (§3 of the study's design
note for this item):**
the design held — minimal span created in `_stream`'s cancel branch via
the existing `start_tool_call_span` path (`_start_tool_telemetry` wraps
it), same event, same four attributes, no-op when the tracer is None.
One refinement, not a deviation: the span is ended with the cancel
result through `end_tool_call_span`, and the `_is_agent` guard matches
`_end_tool_telemetry`'s existing guard for the same call.

## Narrowing (commit `e64e8f55c`, 1 Dec 2026 — supersedes the span gating in `b5a14ba35`)

`fix(telemetry): only record a cancelled call's span when it resolved
an interrupt`, author Arjun Garg <arjun2075@gmail.com>. 2 files,
+55/−10. Directed after an external run of the branch (188 passing on
the branch vs 184 on main for the affected files).

- As first committed, `_record_cancelled_tool_telemetry` opened the
  minimal span for **every** hook-cancelled call on a standard Agent
  with a tracer — including cancellations with no interrupt at all,
  where the span carried no event. That widened telemetry beyond the
  gap being closed.
- Now the span is created **only when a resolved interrupt exists for
  that tool call**: `_record_cancelled_tool_telemetry` first computes
  the tied resolved interrupts through the new `_resolved_interrupts`
  helper (interrupt id prefix match on the call's `toolUseId`, response
  not None — the same tie `_trace_interrupt_resolutions` uses) and
  returns without opening a span when the list is empty. The gating
  condition in the code is:

  ```python
  agent = cast("Agent", ctx.agent)
  if not _resolved_interrupts(agent, ctx.tool_use):
      return
  ```

- `_trace_interrupt_resolutions` now iterates the same helper; the
  terminal (executed-call) path is unchanged. A hook cancel with no
  interrupt therefore behaves exactly as upstream does today: no span,
  no event.

## Tests (full detail in TEST_OUTPUT.txt)

- New test
  `test_executor_stream_with_trace_records_interrupt_resolution_on_hook_cancelled_denial`:
  a denied hook interrupt (`v1:before_tool_call:…`, response `"denied"`)
  whose hook sets `cancel_tool`; asserts the streamed events are the
  cancel + error result, that `trace_interrupt_resolution` was called
  once with the span, the tool use, and the interrupt, and that the
  span was ended with the cancel result.
- New test (narrowing)
  `test_executor_stream_with_trace_records_no_interrupt_resolution_on_hook_cancel_without_interrupt`:
  a hook that sets `cancel_tool` without raising any interrupt; asserts
  the streamed events are the cancel + error result and that
  `start_tool_call_span`, `trace_interrupt_resolution`, and
  `end_tool_call_span` were never called. Negative control: with the
  source stashed back to `b5a14ba35` this test **fails** (the span was
  created); with the narrowing it passes.
- Interrupt-resolution tests: 5 passed (the PR's 3 + the follow-up's 2).
- Affected files (test_executor.py + test_tracer.py): 189 passed
  (188 pre-narrowing; 184 on main — the +1 over the branch is the new
  negative test).
- Directory regression (executors + telemetry): 250 passed.
  Interrupt types: 6 passed.
- ruff format --check, ruff check, mypy: clean on the changed files.

## Capture and checker scoring

- E2E capture (scripted model, approval hook, `unshare -rn`, isolation
  verified from inside) in this capture set: the deny run now emits an
  `execute_tool transfer_funds` span carrying
  `strands.interrupt.resolution` with `strands.interrupt.outcome =
  "deny"`, `gen_ai.tool.name = transfer_funds`,
  `gen_ai.tool.call.id = call-1`, `strands.interrupt.id =
  v1:before_tool_call:call-1:79798ed2-…` — 8 spans (the as-opened PR's
  deny capture had 7). The approve run is unchanged. Ground truth
  (`strands-denial-bundle/effects.jsonl`): exactly one effect, the
  approved run.
- Scored under checker 3.2 (`verifier_output_v3.2.json`):
  deny run — **Q1 established** (one decision record, outcome deny,
  tool_call_id tie); Q2/Q3/Q4 not established, for the same
  capture-format reasons as every Strands bundle row (the converted
  export carries no span timestamps and no resource-side action
  records). The as-opened PR's deny capture scored decision_records=0
  with no action instance at all. Approve run verdicts identical to
  the as-opened capture.
- After the narrowing (`e64e8f55c`), the capture was re-run in the
  namespace: the regenerated bundle is structurally identical to the
  pre-narrowing bundle once volatile fields (timestamps, span/trace
  ids, durations) are scrubbed — same spans, same events, same
  attributes; the deny run still carries the resolution event with
  outcome `"deny"`, and ground truth is still exactly one effect (the
  approved run). The narrowing does not touch this path (the cancelled
  call has a resolved interrupt), so the checker 3.2 scoring above is
  unchanged and the checker-format telemetry in `telemetry/`
  stands as converted.

## Push — succeeded after Arjun added a fork deploy key

History, in order:

1. The first push attempt (account-key wrapper) was refused, verbatim:
   `ERROR: Permission to arjun2075/harness-sdk.git denied to deploy key`
   — the account key authenticates only as a single-repo deploy key.
   No other route was improvised at that point.
2. Arjun added a dedicated deploy key for the fork
   (`strandsfork-deploy-muse`); `b5a14ba35` was pushed to
   `arjun/record-denied-interrupt-on-cancel` on
   `arjun2075/harness-sdk` and verified via the API.
3. The narrowing commit `e64e8f55c` was pushed to the same branch with
   the same key (`b5a14ba35..e64e8f55c`) and verified via the API:
   the follow-up branch head is
   `e64e8f55ccbe21789704c23f339588614f1e817c`, and the PR branch
   `arjun/record-interrupt-resolution-event` is still at
   `24ce7b0e4623` — **PR #6642 was not touched**: nothing was pushed to
   its branch, no comment was made, nothing was opened.

## Files

- `PR_DIFF.patch` — in this capture set: the follow-up branch's diff
  against the PR-branch
  state (`8efc368ea`), now covering both follow-up commits
  (`b5a14ba35` + the narrowing `e64e8f55c`); regenerated after the
  narrowing commit, identical to `git diff 8efc368ea..HEAD`.
- A draft follow-up PR description was prepared and not posted; it is
  not included in this release.
- `TEST_OUTPUT.txt`, `STATUS.md` — this file, in this capture set.
- The capture script (`capture_strands_denial.py`), the capture bundle
  (`strands-denial-bundle/`: spans.json, effects.jsonl, isolation.json,
  README.md), the checker-format telemetry (`telemetry/`), the runs
  index (`runs_index.json`), the checker 3.2 output
  (`verifier_output_v3.2.json`) and the run logs (`logs/`) — in this
  capture set.
- The working clone (branch
  `arjun/record-denied-interrupt-on-cancel`, head `e64e8f55c`,
  pushed to the fork and verified) and the install and audit records
  (the hash-audited install: 176 distribution files audited against
  PyPI digests, 0 mismatches) are not included in this release.
