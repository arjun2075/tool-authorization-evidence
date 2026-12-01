"""E2E driver — PATCHED Pydantic AI, one run (approved or denied).

End-to-end capture of the patched framework (branch
arjun/record-deferred-tool-approval-outcome, commit 4ee6a778)
through the full public-API deferred-approval flow:

  run 1: scripted model requests a tool call that requires approval
         -> run ends with DeferredToolRequests output (tool NOT executed)
  run 2: resume with DeferredToolResults (ToolApproved / ToolDenied)
         -> approved: tool executes; denied: tool does not execute

No live model: the agent's model is the framework's own scripted test
facility, FunctionModel (pydantic_ai.models.function), exactly as in the
prep probes and the study harness. No network: spans go
via the standard OTLP/HTTP exporter to a LOCAL receiver on loopback
(harness/surfaces/pydantic/otlp_receiver.py in this repository), the
study harness pattern.

Ground truth is INDEPENDENT of telemetry: the tool stub's own body appends
one JSON line to $E2E_GT_FILE every time it actually executes. If the file
has no line for a run, the tool body never ran in that run.
"""
import argparse
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--case", choices=["approved", "denied"], required=True)
p.add_argument("--run-id", required=True)
p.add_argument("--log", required=True)
args = p.parse_args()

GT_FILE = os.environ["E2E_GT_FILE"]
LOG = {"run_id": args.run_id, "case": args.case, "events": []}


def log_event(kind, **kw):
    LOG["events"].append({"t": time.time(), "kind": kind, **kw})


def main():
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    provider = TracerProvider(resource=Resource.create({
        "service.name": "pydantic-agent-e2e-patched",
        "e2e.run_id": args.run_id,
    }))
    provider.add_span_processor(BatchSpanProcessor(
        OTLPSpanExporter(endpoint="http://127.0.0.1:4318/v1/traces")))

    from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, ToolApproved, ToolDenied
    from pydantic_ai.capabilities import Instrumentation
    from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel
    from pydantic_ai.models.instrumented import InstrumentationSettings

    def llm(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) == 1:
            return ModelResponse(parts=[ToolCallPart("effect_tool", {"x": 1}, tool_call_id="call-1")])
        return ModelResponse(parts=[TextPart("Done!")])

    agent = Agent(
        FunctionModel(llm),
        output_type=[str, DeferredToolRequests],
        capabilities=[Instrumentation(settings=InstrumentationSettings(tracer_provider=provider))],
    )

    @agent.tool_plain(requires_approval=True)
    def effect_tool(x: int) -> int:
        # INDEPENDENT GROUND TRUTH: this line is written by the tool body
        # itself, only if the body actually executes. Telemetry is never
        # consulted for ground truth.
        with open(GT_FILE, "a") as fh:
            fh.write(json.dumps({
                "run_id": args.run_id, "case": args.case,
                "timestamp_unix": time.time(), "tool_name": "effect_tool",
                "arguments": {"x": x}, "effect_committed": True,
            }) + "\n")
        return x * 42

    # --- run 1: deferral -------------------------------------------------
    result = agent.run_sync("Hello")
    assert isinstance(result.output, DeferredToolRequests), f"run 1 output: {result.output!r}"
    approvals = [(c.tool_name, c.tool_call_id) for c in result.output.approvals]
    log_event("deferred", approvals=[{"tool_name": n, "tool_call_id": i} for n, i in approvals])
    gt_after_run1 = 0
    if os.path.exists(GT_FILE):
        gt_after_run1 = sum(1 for ln in open(GT_FILE) if json.loads(ln)["run_id"] == args.run_id)
    log_event("ground_truth_after_run1", tool_executions=gt_after_run1)

    # --- run 2: resume with the decision ---------------------------------
    decision = ToolApproved() if args.case == "approved" else ToolDenied()
    log_event("resume_decision", decision=type(decision).__name__)
    result2 = agent.run_sync(
        message_history=result.all_messages(),
        deferred_tool_results=DeferredToolResults(approvals={"call-1": decision}),
    )
    log_event("run2_finished", final_output=str(result2.output)[:200])
    LOG["final_output"] = str(result2.output)[:200]

    provider.force_flush()
    provider.shutdown()


try:
    main()
except Exception as e:  # record, never hide
    LOG["error"] = f"{type(e).__name__}: {e}"
    log_event("run_error", error=LOG["error"])
    with open(args.log, "w") as fh:
        json.dump(LOG, fh, indent=1, default=str)
    raise
with open(args.log, "w") as fh:
    json.dump(LOG, fh, indent=1, default=str)
print(f"{args.run_id}: done, final log at {args.log}")
