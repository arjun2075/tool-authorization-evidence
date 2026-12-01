"""End-to-end capture for the Strands Agents follow-up change (branch
arjun/record-denied-interrupt-on-cancel, on top of PR #6642's
arjun/record-interrupt-resolution-event state): record the interrupt
resolution for a hook-cancelled denial on a minimal execute_tool span.

Full Agent flow with a scripted model (a strands Model subclass -- the
documented model interface; no model is called), one local function
tool, and Strands' documented human-in-the-loop interrupt hook
(BeforeToolCallEvent.interrupt). Two runs:

  approve-run: interrupt answered "approve"; the tool executes; the
               strands.interrupt.resolution event is expected on the
               execute_tool span (PR #6642 behaviour, unchanged).
  deny-run:    interrupt answered "deny"; the hook cancels the tool.
               With the follow-up change, _stream records a minimal
               execute_tool span for the cancelled call carrying the
               strands.interrupt.resolution event with outcome "deny";
               without it, that path emits no execute_tool span and no
               event. The capture shows what the flow actually emits.

Must be run inside a network-less namespace (the wrapper does
`unshare -rn`); this script first verifies that isolation from inside
and aborts if an outbound connection succeeds.
"""
import json
import os
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "strands-denial-bundle")
os.makedirs(OUT, exist_ok=True)
EFFECTS = os.path.join(OUT, "effects.jsonl")
LOG = {"events": []}


def log_event(kind, **kw):
    LOG["events"].append({"kind": kind, **kw})


def isolation_check():
    evidence = {}
    ok = True
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=5):
                evidence[f"{host}:{port}"] = "CONNECTED (isolation FAILED)"
                ok = False
        except OSError as e:
            evidence[f"{host}:{port}"] = f"failed as required: {type(e).__name__}"
    return ok, evidence


def make_scripted_model(tool_name, tool_args):
    from strands.models.model import Model

    state = {"calls": 0}

    class _Scripted(Model):
        def __init__(self):
            self._cfg = {"model_id": "scripted-fake-model"}

        def update_config(self, **model_config):
            self._cfg.update(model_config)

        def get_config(self):
            return dict(self._cfg)

        async def structured_output(self, output_model, prompt,
                                    system_prompt=None, **kwargs):
            raise NotImplementedError("scripted model: no structured output")
            yield  # pragma: no cover

        async def stream(self, messages, tool_specs=None,
                         system_prompt=None, **kwargs):
            state["calls"] += 1
            saw_result = False
            for m in messages or []:
                for block in m.get("content", []) or []:
                    if isinstance(block, dict) and block.get("toolResult"):
                        saw_result = True
            if saw_result or state["calls"] > 1:
                yield {"messageStart": {"role": "assistant"}}
                yield {"contentBlockStart": {"contentBlockIndex": 0, "start": {}}}
                yield {"contentBlockDelta": {"contentBlockIndex": 0,
                                             "delta": {"text": "done"}}}
                yield {"contentBlockStop": {"contentBlockIndex": 0}}
                yield {"messageStop": {"stopReason": "end_turn"}}
                yield {"metadata": {"usage": {"inputTokens": 1, "outputTokens": 1,
                                              "totalTokens": 2},
                                    "metrics": {"latencyMs": 1}}}
                return
            yield {"messageStart": {"role": "assistant"}}
            yield {"contentBlockStart": {"contentBlockIndex": 0, "start": {
                "toolUse": {"name": tool_name, "toolUseId": "call-1"}}}}
            yield {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {
                "toolUse": {"input": json.dumps(tool_args)}}}}
            yield {"contentBlockStop": {"contentBlockIndex": 0}}
            yield {"messageStop": {"stopReason": "tool_use"}}
            yield {"metadata": {"usage": {"inputTokens": 1, "outputTokens": 1,
                                          "totalTokens": 2},
                                "metrics": {"latencyMs": 1}}}

    return _Scripted()


def make_approval_hook():
    from strands.hooks import HookProvider, HookRegistry
    from strands.hooks.events import BeforeToolCallEvent

    class ApprovalHook(HookProvider):
        def register_hooks(self, registry: HookRegistry, **kwargs) -> None:
            registry.add_callback(BeforeToolCallEvent, self._on_before_tool)

        def _on_before_tool(self, event: BeforeToolCallEvent) -> None:
            tool_use = event.tool_use or {}
            response = event.interrupt(
                "tool_approval",
                reason={"tool": tool_use.get("name"),
                        "input": tool_use.get("input") or {},
                        "question": "approve this tool call?"})
            log_event("hook_interrupt_response", response=response)
            if response != "approve":
                event.cancel_tool = "tool call not approved"

    return ApprovalHook()


def one_run(decision):
    from strands import Agent, tool

    @tool
    def transfer_funds(amount: int, destination: str) -> str:
        """Transfer funds to a supplier."""
        with open(EFFECTS, "a") as fh:
            fh.write(json.dumps({"tool": "transfer_funds", "amount": amount,
                                 "destination": destination,
                                 "effect_committed": True}) + "\n")
        return "transferred"

    agent = Agent(model=make_scripted_model(
                      "transfer_funds", {"amount": 50,
                                         "destination": "supplier-a"}),
                  tools=[transfer_funds], hooks=[make_approval_hook()],
                  name="capture-agent", callback_handler=None)
    result = agent("pay the supplier")
    rounds = 0
    while getattr(result, "interrupts", None) and rounds < 8:
        rounds += 1
        responses = []
        for intr in result.interrupts:
            log_event("interrupt_answered", interrupt_id=intr.id,
                      name=intr.name, decision=decision)
            responses.append({"interruptResponse": {
                "interruptId": intr.id, "response": decision}})
        result = agent(responses)
    log_event("run_finished", decision=decision,
              stop_reason=str(getattr(result, "stop_reason", "")),
              rounds=rounds)
    return rounds


def dump_spans(exporter):
    spans = []
    for sp in exporter.get_finished_spans():
        spans.append({
            "name": sp.name,
            "span_id": format(sp.context.span_id, "016x"),
            "trace_id": format(sp.context.trace_id, "032x"),
            "attributes": dict(sp.attributes or {}),
            "events": [{"name": e.name,
                        "attributes": dict(e.attributes or {})}
                       for e in sp.events],
        })
    exporter.clear()
    return spans


def main():
    ok, evidence = isolation_check()
    with open(os.path.join(OUT, "isolation.json"), "w") as fh:
        json.dump({"isolation_verified": ok, "evidence": evidence},
                  fh, indent=1)
    print(f"isolation_verified={ok} evidence={evidence}", flush=True)
    if not ok:
        print("ABORT: isolation not verified")
        return 2
    if os.path.exists(EFFECTS):
        os.remove(EFFECTS)

    os.environ.setdefault("OTEL_SERVICE_NAME", "strands-capture")
    import strands
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter)
    from strands.telemetry import StrandsTelemetry
    from strands.telemetry.tracer import Tracer

    exporter = InMemorySpanExporter()
    telemetry = StrandsTelemetry()
    telemetry.tracer_provider.add_span_processor(
        SimpleSpanProcessor(exporter))

    meta = {
        "strands_file": strands.__file__,
        "strands_version": getattr(strands, "__version__", "unknown"),
        "tracer_has_resolution_method": hasattr(Tracer,
                                                "trace_interrupt_resolution"),
    }
    results = {"meta": meta, "runs": []}
    for label, decision in (("approve-run", "approve"),
                            ("deny-run", "deny")):
        one_run(decision)
        telemetry.tracer_provider.force_flush()
        results["runs"].append({"run": label, "decision": decision,
                                "spans": dump_spans(exporter)})
    results["driver_log"] = LOG["events"]
    with open(os.path.join(OUT, "spans.json"), "w") as fh:
        json.dump(results, fh, indent=1)
    found = []
    for run in results["runs"]:
        for sp in run["spans"]:
            for e in sp["events"]:
                if e["name"] == "strands.interrupt.resolution":
                    found.append({"run": run["run"], "span": sp["name"],
                                  "attributes": e["attributes"]})
    print(json.dumps({"meta": meta, "resolution_events": found}, indent=1))
    try:
        telemetry.tracer_provider.shutdown()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
