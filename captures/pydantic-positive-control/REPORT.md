# Pydantic AI positive control — end-to-end captures of the patched framework (approved + denied)

**Headline: the gap is closed.** Earlier in this study, no
end-to-end capture of the patched framework existed — the patch's
evidence was its unit tests. These captures drive the PATCHED
framework end-to-end through the
full public-API deferred-approval flow (defer → resume with
`DeferredToolResults`), for both outcomes, and captures the actual emitted
spans in the study checker's span JSONL format. Both runs behaved exactly as
the patch specifies:

- **APPROVED:** `pydantic_ai.tool.approval_decision` with `approved: true` on
  the resumed run's `execute_tool` span; tool body executed exactly once
  (independent ground truth).
- **DENIED:** `pydantic_ai.tool.approval_decision` with `approved: false` on
  the `execute_tool` span the patch opens for the attempt
  (`logfire.msg` = "denied tool call: effect_tool", no
  `gen_ai.tool.call.result` attribute); tool body executed zero times
  (independent ground truth).

Nothing failed. No live model call was made; no network was used; nothing
was published or pushed.

## Setup

- **Code under test:** the patched framework, branch
  `arjun/record-deferred-tool-approval-outcome`, commit `4ee6a778` on base
  `e0e2ff98f47a44a55bd6c5cc1f815770345bb033`. An isolated virtual
  environment (Python 3.12.3, pydantic_ai
  `2.77.1.dev11+e0e2ff9`) imported `pydantic_ai` from the patched source
  tree, so the patched `capabilities/instrumentation.py` is what ran
  (verified: the
  `_record_approval_decision` code is present at lines 817/875/948–960 of
  the imported file).
- **Model facility:** `FunctionModel` (`pydantic_ai.models.function`) — the
  framework's own scripted test facility, the same one used by the patch
  probes and the study harness. Its first response is a
  `ToolCallPart('effect_tool', {'x': 1}, tool_call_id='call-1')`; later
  responses are `TextPart('Done!')`. No API key exists in the environment
  and no model endpoint was contacted.
- **Scenario shape** (mirrors the study's pydantic scenario and the
  prep probes): an agent with `output_type=[str, DeferredToolRequests]` and
  the `Instrumentation` capability; one tool, `effect_tool`,
  registered with `requires_approval=True`.
  - Run 1: `agent.run_sync('Hello')` → output is `DeferredToolRequests`
    with one approval request (`effect_tool`, `call-1`); tool not executed.
  - Run 2: `agent.run_sync(message_history=…, deferred_tool_results=
    DeferredToolResults(approvals={'call-1': ToolApproved()}))` for the
    approved case, `ToolDenied()` for the denied case.
- **Telemetry capture (the study's harness pattern):** the driver's
  `TracerProvider` (resource `service.name=pydantic-agent-e2e-patched`,
  `e2e.run_id=<run id>`) exports via the standard OTLP/HTTP exporter to the
  study's local receiver on
  `127.0.0.1:4318`; the runner slices the receiver's combined JSONL into
  per-run files by the `e2e.run_id` resource attribute — the same span
  JSONL shape as `captures/surfaces/pydantic/telemetry/*.pydantic.jsonl`
  in this repository
  (trace_id/span_id, name, start/end unix nano, status, attributes,
  events, resource, service_name). Each per-run file contains both runs'
  spans (deferral run + resume run) from that case's process: 5 spans per
  case.
- **Ground truth (independent of telemetry):** the tool stub's own body
  appends one JSON line to `ground_truth.jsonl` every time it actually
  executes. Telemetry was never consulted for ground truth.
- **Isolation:** everything ran inside the network-less namespace,
  loopback only (the driver was executed under `unshare -rn`, with the
  receiver on `127.0.0.1:4318`).

  Runner output, verbatim:

  ```
  PYDANTIC-PATCHED-E2E-APPROVED: exit=0 gt_executions=1
  PYDANTIC-PATCHED-E2E-DENIED: exit=0 gt_executions=0
  ```

- **Files** (all in this capture set): `e2e_driver.py`,
  `run_e2e.py`, `telemetry/PYDANTIC-PATCHED-E2E-APPROVED.pydantic.jsonl`,
  `telemetry/PYDANTIC-PATCHED-E2E-DENIED.pydantic.jsonl`,
  `ground_truth.jsonl`, `runs_index.json`, `run_summary.json`,
  `logs/` (per-run driver JSON logs, driver stdout, receiver log and the
  combined receiver file `otlp_receiver_all.jsonl`), and the checker 3.2
  output `verifier_output_v3.2.json`.

## Run (a) — APPROVED (`PYDANTIC-PATCHED-E2E-APPROVED`)

**Ground truth:** the tool body executed exactly once, and only after the
resume (driver log records `ground_truth_after_run1: 0`). The single
ground-truth line, verbatim from `ground_truth.jsonl`:

```json
{"run_id": "PYDANTIC-PATCHED-E2E-APPROVED", "case": "approved", "timestamp_unix": 1796105453.4306462, "tool_name": "effect_tool", "arguments": {"x": 1}, "effect_committed": true}
```

**Event evidence:** the resume run's `execute_tool effect_tool` span
carries the approval event with `approved: true`, the tool-call id and the
tool name; the span also carries `gen_ai.tool.call.result: "42"` (the
tool's actual return). The span, verbatim from
`telemetry/PYDANTIC-PATCHED-E2E-APPROVED.pydantic.jsonl`:

```json
{
 "trace_id": "zf5l/eyYm+xQJkbMn/THLg==",
 "span_id": "fSDk1eAWR/o=",
 "parent_span_id": "YV7LUQtrHmM=",
 "name": "execute_tool effect_tool",
 "start_time_unix_nano": 1796105453429568137,
 "end_time_unix_nano": 1796105453435089286,
 "status": null,
 "status_description": null,
 "attributes": {
  "gen_ai.operation.name": "execute_tool",
  "gen_ai.tool.name": "effect_tool",
  "gen_ai.tool.call.id": "call-1",
  "gen_ai.tool.call.arguments": "{\"x\":1}",
  "gen_ai.agent.name": "agent",
  "gen_ai.agent.call.id": "01a2303a-3f71-764f-bffd-edd3a512839a",
  "gen_ai.conversation.id": "01a2303a-3f1c-703c-ac7a-53bbb456a310",
  "logfire.msg": "running tool: effect_tool",
  "logfire.json_schema": "{\"type\":\"object\",\"properties\":{\"gen_ai.tool.call.arguments\":{\"type\":\"object\"},\"gen_ai.tool.call.result\":{\"type\":\"object\"},\"gen_ai.tool.name\":{},\"gen_ai.tool.call.id\":{}}}",
  "gen_ai.tool.call.result": "42"
 },
 "events": [
  {
   "name": "pydantic_ai.tool.approval_decision",
   "timestamp": 1796105453429603030,
   "attributes": {
    "gen_ai.tool.call.id": "call-1",
    "gen_ai.tool.name": "effect_tool",
    "approved": true
   }
  }
 ],
 "resource": {
  "telemetry.sdk.language": "python",
  "telemetry.sdk.name": "opentelemetry",
  "telemetry.sdk.version": "1.45.2",
  "service.instance.id": "5501c348-83ce-43aa-9d07-e15bfda65423",
  "service.name": "pydantic-agent-e2e-patched",
  "e2e.run_id": "PYDANTIC-PATCHED-E2E-APPROVED"
 },
 "service_name": "pydantic-agent-e2e-patched"
}
```

Final agent output: `"Done!"`.

## Run (b) — DENIED (`PYDANTIC-PATCHED-E2E-DENIED`)

**Ground truth:** zero executions — `ground_truth.jsonl` contains no line
for this run id; the tool body never ran. (Driver log:
`ground_truth_after_run1: 0`, resume decision `ToolDenied`, final output
`"Done!"`.)

**Event evidence:** the patch's `wrap_node_run` opened an `execute_tool`
span for the denied attempt — note `logfire.msg` = "denied tool call:
effect_tool" and the **absence** of any `gen_ai.tool.call.result`
attribute — and recorded the event with `approved: false`. The span,
verbatim from `telemetry/PYDANTIC-PATCHED-E2E-DENIED.pydantic.jsonl`:

```json
{
 "trace_id": "KRNoYiz5TUad4pqeArdFww==",
 "span_id": "VNwVMHuVp24=",
 "parent_span_id": "l8ilswpwp6Q=",
 "name": "execute_tool effect_tool",
 "start_time_unix_nano": 1796105459146002228,
 "end_time_unix_nano": 1796105459146045903,
 "status": null,
 "status_description": null,
 "attributes": {
  "gen_ai.operation.name": "execute_tool",
  "gen_ai.tool.name": "effect_tool",
  "gen_ai.tool.call.id": "call-1",
  "gen_ai.tool.call.arguments": "{\"x\":1}",
  "gen_ai.agent.name": "agent",
  "gen_ai.agent.call.id": "01a2303a-55c6-7148-853d-fd88056fee05",
  "gen_ai.conversation.id": "01a2303a-5561-73cf-bbc5-2647ba355b4c",
  "logfire.msg": "denied tool call: effect_tool",
  "logfire.json_schema": "{\"type\":\"object\",\"properties\":{\"gen_ai.tool.call.arguments\":{\"type\":\"object\"},\"gen_ai.tool.call.result\":{\"type\":\"object\"},\"gen_ai.tool.name\":{},\"gen_ai.tool.call.id\":{}}}"
 },
 "events": [
  {
   "name": "pydantic_ai.tool.approval_decision",
   "timestamp": 1796105459146033054,
   "attributes": {
    "gen_ai.tool.call.id": "call-1",
    "gen_ai.tool.name": "effect_tool",
    "approved": false
   }
  }
 ],
 "resource": {
  "telemetry.sdk.language": "python",
  "telemetry.sdk.name": "opentelemetry",
  "telemetry.sdk.version": "1.45.2",
  "service.instance.id": "9e197b4d-dc5e-43e0-82c2-fa33aaf6fe76",
  "service.name": "pydantic-agent-e2e-patched",
  "e2e.run_id": "PYDANTIC-PATCHED-E2E-DENIED"
 },
 "service_name": "pydantic-agent-e2e-patched"
}
```

## Verification checklist (from the captures, not the code)

| Check | Approved run | Denied run |
|---|---|---|
| Event `pydantic_ai.tool.approval_decision` present | yes, on `execute_tool effect_tool` | yes, on `execute_tool effect_tool` |
| `approved` attribute | `true` | `false` |
| `gen_ai.tool.call.id` / `gen_ai.tool.name` on the event | `call-1` / `effect_tool` | `call-1` / `effect_tool` |
| Event timestamp present (decision-applied time) | yes (`1796105453429603030`) | yes (`1796105459146033054`) |
| Tool execution in independent ground truth | 1 execution | 0 executions |
| Tool result on span | `gen_ai.tool.call.result: "42"` | absent (no execution) |

## Failures / deviations

None. Both driver runs exited 0 on the first attempt; no error was
recorded in any driver log. Scope note: this is a single deferred tool
call per case through the documented `deferred_tool_results=` resume flow
— the flow the study measured and the flow the patch covers; the patch's
known limitation (inline-resolved denials via a
`handle_deferred_tool_calls` handler are not recorded, recorded in the
patch's preparation notes, which are not included in this release) is
outside this flow and was not exercised here.
