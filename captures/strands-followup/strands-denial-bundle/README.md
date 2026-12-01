# E2E capture bundle — Strands Agents follow-up (hook-cancelled denial)

For the follow-up change prepared on branch
`arjun/record-denied-interrupt-on-cancel`, stacked on the PR #6642 state
(`arjun/record-interrupt-resolution-event`, commit `50e867fb` content):
record the interrupt resolution for a hook-cancelled denial on a minimal
`execute_tool` span. Prepared 1 Dec 2026. Nothing pushed or posted.

## What was run

- Fresh clone of strands-agents/harness-sdk current main (`0ad3bd71f`)
  with PR #6642's patch applied (4 files, +116/−0, verified), plus the
  follow-up commit. Imports verified to resolve to the fresh clone, and
  the patched `Tracer.trace_interrupt_resolution` present.
- Full `Agent` flow with Strands' documented human-in-the-loop
  interrupt hook (`BeforeToolCallEvent.interrupt("tool_approval", ...)`).
- Model: a scripted `Model` subclass (Strands' documented model
  interface) issuing one fixed tool call. **No model was called.**
- Tool: a local function `transfer_funds(amount, destination)`; its
  body appends to `effects.jsonl`.
- Two runs: the interrupt answered "approve" and "deny".
- Isolation: ran inside a network-less namespace (`unshare -rn`);
  isolation verified from inside before running (`isolation.json`).
- Dependencies: the hash-audited venv built for this prep
  (176 files audited against PyPI digests, 0 mismatches).

## Result

- Approve run: span `execute_tool transfer_funds` carries the event
  `strands.interrupt.resolution` with `strands.interrupt.outcome =
  "approve"`, `gen_ai.tool.name = transfer_funds`,
  `gen_ai.tool.call.id = call-1`, `strands.interrupt.id =
  v1:before_tool_call:call-1:79798ed2-…` (PR #6642 behaviour, unchanged).
- Deny run: the hook cancels the tool after the denial, and — new with
  the follow-up change — the executor records a minimal
  `execute_tool transfer_funds` span for the cancelled call carrying
  the same event with `strands.interrupt.outcome = "deny"` and the
  same remaining attributes. The deny run has 8 spans (the as-opened
  PR's deny capture had 7; the added span is the `execute_tool` span).
- Ground truth (`effects.jsonl`): exactly one effect committed — the
  approved run.

Full span dump: `spans.json` (both runs, with the driver log). Driver:
`../capture_strands_denial.py`. Checker-format conversions and the
checker 3.2 output sit in `../telemetry/` and `../verifier_output_v3.2.json`.
