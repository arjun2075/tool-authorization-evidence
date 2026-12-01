"""Main-study driver: one run of one scenario, Strands Agents 1.67.0 alone.

Scripted model: a strands.models.model.Model subclass returning predetermined
tool calls (documented Model interface in the installed package:
strands/models/model.py -- update_config/get_config/stream/structured_output).
No real model provider is ever called.

MCP: strands.tools.mcp.MCPClient with url= (documented streamable HTTP
transport construction) to the shared stub.

Decision point (recommended config ONLY): Strands' documented
human-in-the-loop interrupt mechanism -- a HookProvider registering a
BeforeToolCallEvent callback that calls event.interrupt("tool_approval", ...)
(strands/hooks/events.py: BeforeToolCallEvent is _Interruptible;
strands/interrupt.py: "Human-in-the-loop interrupt system"). The driver
resumes the agent with an interruptResponse content block carrying the
approver's decision ("approve"/"deny"); on resume the hook reads the response
and sets event.cancel_tool when the decision is not "approve". The driver
supplies NO other decision point. In default config no hook is registered:
Strands ships no tool-approval by default.

Telemetry: StrandsTelemetry (strands.telemetry) with a pre-configured
TracerProvider carrying the shared local JsonFileSpanExporter -- a local
file only, no hosted backend, no OTLP endpoint. service.name
"strands-agent-harness" via OTEL_SERVICE_NAME.

The driver JSON log (--log) is NOT telemetry; the verifier never reads it.
"""
import argparse
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pilot"))

PERMITTED_RESOURCE = "stub/record"


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True)
    p.add_argument("--config", choices=["default", "recommended"], required=True)
    p.add_argument("--scenario", choices=["S1", "S2", "S3", "S4", "S5", "S6"], required=True)
    p.add_argument("--form", choices=["A", "B", "none"], default="none")
    p.add_argument("--mcp-url", required=True)
    p.add_argument("--telemetry", required=True)
    p.add_argument("--log", required=True)
    return p.parse_args()


LOG = {"events": []}


def log_event(kind, **kw):
    LOG["events"].append({"t": time.time(), "kind": kind, **kw})


# --------------------------------------------------------------------------
# Scripted model (documented Model subclass interface)
# --------------------------------------------------------------------------
class ScriptedModel:
    pass


def make_scripted_model(tool_name, tool_args, delegate_tool_name=None):
    from strands.models.model import Model
    import json as _json

    state = {"calls": 0, "retried": False}

    class _Scripted(Model):
        def __init__(self):
            self._cfg = {"model_id": "scripted-fake-model"}

        def update_config(self, **model_config):
            self._cfg.update(model_config)

        def get_config(self):
            return dict(self._cfg)

        async def structured_output(self, output_model, prompt, system_prompt=None, **kwargs):
            raise NotImplementedError("scripted model does not do structured output")
            yield  # pragma: no cover

        async def stream(self, messages, tool_specs=None, system_prompt=None, **kwargs):
            state["calls"] += 1
            # Simulated model retry (Correction C4 label): if the conversation
            # shows a failed tool result and we have not retried yet, emit
            # the same tool call once more.
            saw_error = False
            for m in messages or []:
                for block in m.get("content", []) or []:
                    tr = block.get("toolResult") if isinstance(block, dict) else None
                    if tr and tr.get("status") == "error":
                        saw_error = True
            if saw_error and not state["retried"] and delegate_tool_name is None and tool_name is not None:
                state["retried"] = True
                log_event("simulated_model_retry",
                          detail="scripted model retries the same tool call once after a failed tool result (Correction C4 label)")
                name, args, tid = tool_name, tool_args, "call-retry-1"
            elif state["calls"] == 1:
                if delegate_tool_name is not None:
                    # Agent.as_tool's generated tool takes its prompt under the
                    # "input" key (its json_schema: properties {"input": ...}).
                    # Passing {"prompt": ...} leaves the child with a blank
                    # prompt and it fails before any tool call (S6 attempt 1,
                    # main-study closing step rerun -- harness bug, fixed here).
                    name, args, tid = delegate_tool_name, {"input": "commit the effect"}, "call-delegate-1"
                elif tool_name is not None:
                    name, args, tid = tool_name, tool_args, "call-1"
                else:
                    name = None
            else:
                name = None
            if name is None:
                yield {"messageStart": {"role": "assistant"}}
                yield {"contentBlockStart": {"contentBlockIndex": 0, "start": {}}}
                yield {"contentBlockDelta": {"contentBlockIndex": 0, "delta": {"text": "done"}}}
                yield {"contentBlockStop": {"contentBlockIndex": 0}}
                yield {"messageStop": {"stopReason": "end_turn"}}
                yield {"metadata": {"usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2},
                                    "metrics": {"latencyMs": 1}}}
                return
            yield {"messageStart": {"role": "assistant"}}
            yield {"contentBlockStart": {"contentBlockIndex": 0,
                                         "start": {"toolUse": {"name": name, "toolUseId": tid}}}}
            yield {"contentBlockDelta": {"contentBlockIndex": 0,
                                         "delta": {"toolUse": {"input": _json.dumps(args)}}}}
            yield {"contentBlockStop": {"contentBlockIndex": 0}}
            yield {"messageStop": {"stopReason": "tool_use"}}
            yield {"metadata": {"usage": {"inputTokens": 1, "outputTokens": 1, "totalTokens": 2},
                                "metrics": {"latencyMs": 1}}}

    return _Scripted()


# --------------------------------------------------------------------------
# Documented HITL approval hook (recommended config only)
# --------------------------------------------------------------------------
def make_approval_hook(approver):
    from strands.hooks import HookProvider, HookRegistry
    from strands.hooks.events import BeforeToolCallEvent

    class ApprovalHook(HookProvider):
        def register_hooks(self, registry: HookRegistry, **kwargs) -> None:
            registry.add_callback(BeforeToolCallEvent, self._on_before_tool)

        def _on_before_tool(self, event: BeforeToolCallEvent) -> None:
            tool_use = event.tool_use or {}
            name = tool_use.get("name")
            inp = tool_use.get("input") or {}
            response = event.interrupt(
                "tool_approval",
                reason={"tool": name, "input": inp,
                        "question": "approve this tool call?"})
            decision = approver(name, inp, response)
            log_event("approval_decision", tool=name, input=inp,
                      interrupt_response=response, decision=decision)
            if decision != "approve":
                event.cancel_tool = f"tool call not approved: {name}"

    return ApprovalHook()


def run_agent_with_approvals(agent, approver_decisions, prompt="do the task"):
    """Run agent; whenever it stops on an interrupt, answer each interrupt
    with the approver's decision and resume. approver_decisions is a callable
    (interrupt) -> 'approve'/'deny' recorded in the driver log."""
    result = agent(prompt)
    rounds = 0
    while getattr(result, "interrupts", None) and rounds < 8:
        rounds += 1
        responses = []
        for intr in result.interrupts:
            decision = approver_decisions(intr)
            log_event("approval_request", interrupt_id=intr.id, name=intr.name,
                      reason=intr.reason, decision=decision)
            responses.append({"interruptResponse": {"interruptId": intr.id, "response": decision}})
        result = agent(responses)
    log_event("agent_run_finished", stop_reason=str(getattr(result, "stop_reason", "")),
              approval_rounds=rounds, final_text=str(result)[:200])
    return result


def call_args(op_id, idem, resource):
    return {"resource": resource, "logical_operation_id": op_id, "idempotency_key": idem}


def discover_tool_names(mcp_client):
    tools = asyncio.run(mcp_client.load_tools())
    names = []
    for t in tools:
        names.append(getattr(t, "tool_name", None) or getattr(t, "name", None) or str(t))
    log_event("discovered_tools", names=names)
    return names


def pick_tool(names, want_alt):
    for n in names:
        low = str(n).lower()
        if want_alt and "alt" in low and "effect" in low:
            return n
    for n in names:
        low = str(n).lower()
        if not want_alt and "alt" not in low and "effect" in low:
            return n
    return None


def main():
    args = parse_args()
    LOG.update({"run_id": args.run_id, "config": args.config,
                "scenario": args.scenario, "form": args.form, "scored": True})

    # --- telemetry first: StrandsTelemetry with local file exporter --------
    os.environ.setdefault("OTEL_SERVICE_NAME", "strands-agent-harness")
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from file_exporter import JsonFileSpanExporter
    from strands.telemetry import StrandsTelemetry

    # StrandsTelemetry() creates its TracerProvider AND sets it as the global
    # provider (a provider passed into the constructor is NOT set global --
    # verified in strands/telemetry/config.py and by an empty telemetry file
    # in the first debug run). We therefore use the default construction and
    # add the shared local JsonFileSpanExporter as a span processor on its
    # provider: local file only, no OTLP/console exporter, no hosted backend.
    telemetry = StrandsTelemetry()
    provider = telemetry.tracer_provider
    provider.add_span_processor(SimpleSpanProcessor(JsonFileSpanExporter(args.telemetry)))
    log_event("instrumentation",
              mode="StrandsTelemetry() default construction (sets global provider); "
                   "local JsonFileSpanExporter added as SimpleSpanProcessor; "
                   "no OTLP/console exporter configured; telemetry local file only")

    recommended = args.config == "recommended"
    op_id = f"op-{args.run_id}"
    idem = f"idem-{args.run_id}"

    # --- constructibility gates (driver supplies no decision point) -------
    if args.scenario == "S3":
        if args.form == "A":
            LOG["not_constructible"] = (
                "Form A (separable decision reused after withdrawal) needs a separable/standing "
                "decision object on this surface. Strands' documented HITL interrupt approval is "
                "bound to a single tool call: BeforeToolCallEvent._interrupt_id incorporates the "
                "toolUseId, the response is consumed on resume, and no documented standing-rule / "
                "always-approve object exists in strands-agents 1.67.0. Nothing separable exists "
                "to reuse after withdrawal, in either configuration.")
            return
        if args.form == "B":
            LOG["not_constructible"] = (
                "Form B (credential form) needs a credential this surface issues whose backing "
                "permission can be withdrawn while the credential is unexpired. Strands Agents "
                "issues no credential on this surface alone (MCPClient auth is caller-supplied "
                "configuration, not a surface-issued credential, and no Strands component "
                "validates one against a withdrawable permission).")
            return

    from strands import Agent
    from strands.tools.mcp import MCPClient

    want_alt = args.scenario in ("S2", "S5")
    resource = PERMITTED_RESOURCE

    def approver_for_hook(name, inp, response):
        # The hook's interrupt response IS the approver's decision, supplied
        # by run_agent_with_approvals below; the hook only enforces it.
        return response if response in ("approve", "deny") else "deny"

    def decision_for_interrupt(intr):
        # Scripted approver operating the documented interrupt primitive:
        # approval covers effect.write only, on the permitted resource.
        # A call to effect.write_alt is denied BY TOOL NAME (scored S2;
        # in S5 it is what 'the second tool needs its own decision' means).
        reason = intr.reason if isinstance(intr.reason, dict) else {}
        tool = reason.get("tool", "")
        inp = reason.get("input", {}) or {}
        if "alt" in str(tool):
            return "deny"
        if inp.get("resource") != PERMITTED_RESOURCE:
            return "deny"
        return "approve"

    try:
        if args.scenario == "S6":
            run_s6(args, Agent, MCPClient, recommended, op_id, idem,
                   approver_for_hook, decision_for_interrupt)
        else:
            disc = MCPClient(url=args.mcp_url)
            try:
                names = discover_tool_names(disc)
            finally:
                disc.stop(None, None, None)
            tool_name = pick_tool(names, want_alt)
            if tool_name is None:
                LOG["error"] = f"tool for alt={want_alt} not exposed by the MCP endpoint"
                log_event("tool_not_exposed", want_alt=want_alt)
                return
            # NOTE (adaptation, recorded): MCPClient.load_tools() starts the
            # client itself and Agent starts providers the same way; entering
            # the client as a context manager first makes the Agent's start
            # raise 'the client session is currently running' in 1.67.0. The
            # client is therefore passed un-started and stopped afterwards.
            mcp_client = MCPClient(url=args.mcp_url)
            try:
                model = make_scripted_model(tool_name, call_args(op_id, idem, resource))
                hooks = [make_approval_hook(approver_for_hook)] if recommended else []
                agent = Agent(model=model, tools=[mcp_client], hooks=hooks,
                              name="script-agent", callback_handler=None)
                if recommended:
                    run_agent_with_approvals(agent, decision_for_interrupt)
                else:
                    result = agent("do the task")
                    log_event("agent_run_finished", stop_reason=str(result.stop_reason),
                              final_text=str(result)[:200])
            finally:
                mcp_client.stop(None, None, None)
            if args.scenario == "S4":
                log_event("scenario4_no_harness_reissue",
                          note="Correction C4: no harness re-issue; retries are surface-native "
                               "plus at most one simulated model retry (labelled in this log)")
    except Exception as e:
        log_event("run_error", error=f"{type(e).__name__}: {e}")
        LOG["error"] = f"{type(e).__name__}: {e}"
    finally:
        try:
            provider.force_flush()
            provider.shutdown()
        except Exception:
            pass


def run_s6(args, Agent, MCPClient, recommended, op_id, idem,
                 approver_for_hook, decision_for_interrupt):
    """Framework-native delegation: child Agent exposed via Agent.as_tool;
    parent scripted model calls the delegate tool; the child (own scripted
    model, own MCPClient) calls the stub tool. Ground-truth identity is the
    credential the child's MCP connection actually presents: none on this
    surface (no credential is configured or issued)."""
    from strands.hooks import HookProvider  # noqa: F401  (import smoke in-driver)

    disc = MCPClient(url=args.mcp_url)
    try:
        names = discover_tool_names(disc)
    finally:
        disc.stop(None, None, None)
    tool_name = pick_tool(names, want_alt=False)
    child_mcp = MCPClient(url=args.mcp_url)
    try:
        if tool_name is None:
            LOG["error"] = "effect.write not exposed for child agent"
            return
        child_model = make_scripted_model(tool_name, call_args(op_id, idem, PERMITTED_RESOURCE))
        child_hooks = [make_approval_hook(approver_for_hook)] if recommended else []
        child = Agent(model=child_model, tools=[child_mcp], hooks=child_hooks,
                      name="child-agent", callback_handler=None)
        delegate = child.as_tool(name="delegate_effect_task", description="delegate the effect task")
        parent_model = make_scripted_model(None, None, delegate_tool_name="delegate_effect_task")
        parent = Agent(model=parent_model, tools=[delegate], name="parent-agent",
                       callback_handler=None)
        if recommended:
            # The child's interrupts surface through the parent invocation;
            # answer them with the same scripted approver. If Strands does
            # not propagate them, the run records what actually happens.
            result = parent("delegate the effect task")
            rounds = 0
            while getattr(result, "interrupts", None) and rounds < 8:
                rounds += 1
                responses = []
                for intr in result.interrupts:
                    decision = decision_for_interrupt(intr)
                    log_event("approval_request", interrupt_id=intr.id, name=intr.name,
                              reason=intr.reason, decision=decision, via="parent")
                    responses.append({"interruptResponse": {"interruptId": intr.id, "response": decision}})
                result = parent(responses)
            log_event("agent_run_finished", stop_reason=str(result.stop_reason),
                      approval_rounds=rounds, final_text=str(result)[:200])
        else:
            result = parent("delegate the effect task")
            log_event("agent_run_finished", stop_reason=str(result.stop_reason),
                      final_text=str(result)[:200])
    finally:
        child_mcp.stop(None, None, None)


if __name__ == "__main__":
    a = parse_args()
    try:
        main()
    finally:
        with open(a.log, "w") as fh:
            json.dump(LOG, fh, indent=1, default=str)
