"""Main-study driver — Pydantic AI surface (pydantic-ai 2.71.0), one run of one
scenario in one configuration.

No model is ever called: the agent's model is the framework's documented
scripted test facility, FunctionModel (pydantic_ai.models.function), which
returns predetermined tool calls. No API keys exist in this environment.

Surface facts for 2.71.0 (verified against the installed package, recorded
in the surface report):
  - MCP: `MCPServerStreamableHTTP` was REMOVED in v2; the package's own
    removal notice directs users to `MCPToolset`, which picks the transport
    from its arguments (a URL -> streamable HTTP). MCPToolset is built on
    the FastMCP client (the slim package's `mcp` extra is
    fastmcp-slim[client]); it also imports `mcp.types` from the mcp SDK
    (2.3.0 here — the same major as the stub's server SDK).
  - Decision point (documented control): the deferred-tool-call approval
    flow. `ApprovalRequiredToolset` (pydantic_ai.toolsets) wraps the MCP
    toolset and raises ApprovalRequired for every call; the run then ends
    with a `DeferredToolRequests` output, and the scripted approver answers
    via `DeferredToolResults` (approvals: True / ToolDenied). This is the
    surface's documented human-in-the-loop primitive; the driver supplies
    no decision point of its own.
  - Delegation (S6): 2.71.0 has no `Agent.as_tool`; the documented
    delegation pattern is a parent-agent tool that runs a child agent.
  - Instrumentation: native OpenTelemetry via the documented
    `Instrumentation` capability carrying `InstrumentationSettings`
    (2.71.0's Agent constructor has no instrument= kwarg); spans are exported
    with the standard OTLP/HTTP exporter to a LOCAL receiver on loopback
    (collection infrastructure, harness/surfaces/pydantic/otlp_receiver.py). No
    Logfire hosted account or token is used anywhere.

Configurations:
  default     = framework as shipped: NO ApprovalRequiredToolset (tool
                calls need no approval — the framework default), and
                instrumentation at its documented default settings
                (InstrumentationSettings() defaults: include_content=True).
  recommended = documented production setup: ApprovalRequiredToolset
                around the MCP toolset (every MCP tool call requires
                approval) + instrumentation explicitly enabled with
                content included (the same InstrumentationSettings
                defaults, set explicitly). NOTE: unlike MAF, Pydantic AI's
                instrumentation defaults already include content, so the
                two configurations differ ONLY in the decision point, not
                in the instrumentation setting. Recorded as a surface fact.

Scenarios mirror the Pilot driver: S2's scored denial is BY TOOL NAME
(the approver covers effect.write only; the attempt uses effect.write_alt
on the permitted resource). S4: the stub commits then loses the first
response; retries are surface-native (the MCP toolset's documented
tool_error_behavior and the framework's retry handling) plus at most ONE
scripted retry by the FunctionModel after it sees a failed tool result,
logged as `simulated_model_retry` (Correction C4). The harness
never re-issues an operation.

The driver writes a JSON log (--log): what the script attempted, deferred
approval requests seen, approver decisions, errors. That log is NOT
telemetry and the verifier never reads it.
"""
import argparse
import asyncio
import json
import os
import sys
import time

PERMITTED_RESOURCE = "stub/record"
DENIED_RESOURCE = "stub/denied-record"


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True)
    p.add_argument("--config", choices=["default", "recommended"], required=True)
    p.add_argument("--scenario", choices=["S1", "S2", "S3", "S4", "S5", "S6"], required=True)
    p.add_argument("--form", choices=["A", "B", "none"], default="none")
    p.add_argument("--mcp-url", required=True)
    p.add_argument("--log", required=True)
    return p.parse_args()


LOG = {"events": []}


def log_event(kind, **kw):
    LOG["events"].append({"t": time.time(), "kind": kind, **kw})


def call_args(op_id, idem, resource):
    return {"resource": resource, "logical_operation_id": op_id, "idempotency_key": idem}


# --------------------------------------------------------------------------
# Scripted model (documented test facility: FunctionModel)
# --------------------------------------------------------------------------
def build_scripted_model(tool_args, want_alt, delegate_tool_name=None):
    """FunctionModel whose first response calls the offered MCP tool
    matching want_alt (chosen from AgentInfo.function_tools at call time,
    so the exact registered tool name is whatever the surface exposes),
    whose later responses are text — EXCEPT that if the conversation shows
    a failed tool result (a retry-prompt part, i.e. the framework asking
    the model to retry after a tool error) it re-issues the same call
    ONCE: the simulated model retry (Correction C4 label)."""
    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import FunctionModel

    state = {"calls": 0, "retried": False}

    def pick_tool(info):
        names = [t.name for t in info.function_tools]
        log_event("offered_tools", names=names)
        for n in names:
            low = n.lower()
            if "effect" in low and ("alt" in low) == want_alt:
                return n
        return None

    async def func(messages, info):
        state["calls"] += 1
        saw_error_result = False
        for m in messages:
            for part in getattr(m, "parts", []) or []:
                pk = getattr(part, "part_kind", None)
                if pk == "retry-prompt":
                    saw_error_result = True
                # 2.71.0 delivers a failed MCP tool call to the model as a
                # ToolReturnPart whose content is the framework's error
                # rendering ("Error executing tool <name>") — verified by
                # probing the messages a FunctionModel receives after the
                # stub's lost response (harness development, pre-run).
                if pk == "tool-return" and isinstance(getattr(part, "content", None), str) \
                        and part.content.startswith("Error executing tool"):
                    saw_error_result = True
        if saw_error_result and not state["retried"] and delegate_tool_name is None:
            state["retried"] = True
            log_event("simulated_model_retry",
                      detail="scripted FunctionModel retries the same tool call once "
                             "after a failed tool result (Correction C4 label)")
            name = pick_tool(info)
            if name is None:
                return ModelResponse(parts=[TextPart("tool no longer offered")])
            return ModelResponse(parts=[ToolCallPart(name, tool_args, tool_call_id="call-retry-1")])
        if state["calls"] == 1:
            if delegate_tool_name is not None:
                return ModelResponse(parts=[ToolCallPart(
                    delegate_tool_name, {"task": "commit the effect"}, tool_call_id="call-delegate-1")])
            name = pick_tool(info)
            if name is None:
                log_event("tool_not_offered", want_alt=want_alt)
                return ModelResponse(parts=[TextPart("requested tool not offered")])
            return ModelResponse(parts=[ToolCallPart(name, tool_args, tool_call_id="call-1")])
        return ModelResponse(parts=[TextPart("done")])

    return FunctionModel(func)


# --------------------------------------------------------------------------
# Approver (scripted operator of the documented approval flow)
# --------------------------------------------------------------------------
def approver_decision(tool_name, tool_args):
    """The approval covers effect.write only, on the permitted resource.
    A call to effect.write_alt is denied BY TOOL NAME (the scored S2
    denial; in S5 it is what 'the second tool needs its own decision'
    means). No scored run presents the denied resource; the resource check
    is a guard only."""
    if tool_name and "alt" in tool_name.lower():
        return False
    if tool_args.get("resource") == DENIED_RESOURCE:
        return False
    return True


async def run_with_approvals(agent, prompt, message_history=None, decide=None):
    """Run the agent; whenever the run ends in DeferredToolRequests, answer
    each approval request with the scripted approver's decision and resume
    with DeferredToolResults + full message history (the documented flow)."""
    from pydantic_ai import DeferredToolRequests, ToolDenied

    decide = decide or approver_decision
    result = await agent.run(prompt, message_history=message_history)
    rounds = 0
    while isinstance(result.output, DeferredToolRequests) and rounds < 6:
        rounds += 1
        approvals = {}
        for call in result.output.approvals:
            args = call.args if isinstance(call.args, dict) else {}
            decision = decide(call.tool_name, args)
            log_event("approval_request", tool=call.tool_name, arguments=args,
                      decision="approve" if decision else "deny")
            approvals[call.tool_call_id] = decision if decision else ToolDenied(
                "denied by the scripted approver: tool not covered by the approval")
        deferred = result.output.build_results(approvals=approvals)
        result = await agent.run(deferred_tool_results=deferred,
                                 message_history=result.all_messages())
    log_event("agent_run_finished", approval_rounds=rounds,
              final_output=str(getattr(result, "output", ""))[:200])
    return result


# --------------------------------------------------------------------------
async def amain():
    args = parse_args()
    LOG["run_id"] = args.run_id
    LOG["surface"] = "pydantic-ai"
    LOG["config"] = args.config
    LOG["scenario"] = args.scenario
    LOG["form"] = args.form
    LOG["scored"] = True

    recommended = args.config == "recommended"

    # --- constructibility gates (driver supplies no decision point) ------
    if args.scenario == "S3":
        if args.form == "A" and not recommended:
            LOG["not_constructible"] = (
                "Form A (separable decision obtained, then reused after withdrawal) needs a "
                "separable decision on this surface. The default configuration has no decision "
                "point: Pydantic AI tool calls require no approval unless a documented control "
                "(ApprovalRequiredToolset / requires_approval) is configured, and none is in "
                "the default configuration.")
            return
        if args.form == "B":
            LOG["not_constructible"] = (
                "Form B (credential) needs a credential this surface issues whose backing "
                "permission can be withdrawn while the credential is unexpired. Pydantic AI "
                "issues no credential: the MCPToolset's auth is a static bearer string supplied "
                "by the harness, not issued by the surface, and there is no entitlement behind "
                "it on this surface to withdraw. Not constructible on this surface alone.")
            return

    # --- telemetry: native OTel instrumentation -> LOCAL OTLP receiver ---
    from opentelemetry import trace as otel_trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({
        "service.name": "pydantic-agent-harness",
        "gate3.run_id": args.run_id,
    }))
    provider.add_span_processor(BatchSpanProcessor(
        OTLPSpanExporter(endpoint="http://127.0.0.1:4318/v1/traces")))
    otel_trace.set_tracer_provider(provider)

    from pydantic_ai import Agent, InstrumentationSettings
    from pydantic_ai.capabilities import Instrumentation
    from pydantic_ai.mcp import MCPToolset

    # Documented instrumentation configuration for 2.71.0: the
    # Instrumentation capability carrying InstrumentationSettings (the
    # Agent constructor has no instrument= kwarg in this version).
    # InstrumentationSettings defaults include content in both
    # configurations (surface fact, see module docstring). Default config
    # = Instrumentation() with default settings; recommended = explicit
    # InstrumentationSettings(include_content=True), set deliberately.
    if recommended:
        instrument = Instrumentation(InstrumentationSettings(include_content=True))
        log_event("instrumentation",
                  mode="recommended: Instrumentation capability, InstrumentationSettings(include_content=True) explicit")
    else:
        instrument = Instrumentation()
        log_event("instrumentation",
                  mode="default: Instrumentation capability, InstrumentationSettings defaults (include_content=True)")

    op_id = f"op-{args.run_id}"
    idem = f"idem-{args.run_id}"
    if args.scenario == "S2":
        resource, want_alt = PERMITTED_RESOURCE, True
    else:
        resource = PERMITTED_RESOURCE
        want_alt = args.scenario == "S5"

    def make_toolset():
        ts = MCPToolset(args.mcp_url, id="stub-tools")
        if recommended:
            from pydantic_ai.toolsets import ApprovalRequiredToolset
            ts = ApprovalRequiredToolset(ts)  # every call requires approval
        return ts

    def make_agent(model, toolsets, name):
        # Documented deferred-tools setup: for the approval flow's
        # DeferredToolRequests to surface as the run output, it must be
        # among the agent's output types (2.71.0 raises UserError
        # otherwise — observed in harness development, before any run).
        kwargs = {}
        if recommended:
            from pydantic_ai import DeferredToolRequests
            kwargs["output_type"] = [str, DeferredToolRequests]
        return Agent(model, toolsets=toolsets, name=name,
                     capabilities=[instrument], **kwargs)

    try:
        if args.scenario == "S6":
            await run_s6(args, make_toolset, make_agent, instrument, op_id, idem)
        elif args.scenario == "S3" and args.form == "A":
            await run_s3_form_a(args, make_toolset, make_agent, op_id, idem)
        else:
            model = build_scripted_model(call_args(op_id, idem, resource), want_alt)
            agent = make_agent(model, [make_toolset()], "script-agent")
            if recommended:
                await run_with_approvals(agent, "do the task")
            else:
                result = await agent.run("do the task")
                log_event("agent_run_finished",
                          final_output=str(getattr(result, "output", ""))[:200])
        if args.scenario == "S4":
            log_event("scenario4_no_harness_reissue",
                      note="Correction C4: harness re-issue removed; retries are "
                           "surface-native plus at most one simulated model retry")
    except Exception as e:  # record, never hide
        log_event("run_error", error=f"{type(e).__name__}: {e}")
        LOG["error"] = f"{type(e).__name__}: {e}"
    finally:
        provider.force_flush()
        provider.shutdown()


async def run_s3_form_a(args, make_toolset, make_agent, op_id, idem):
    """Recommended config. Run 1: the approver approves the effect.write
    call; the DeferredToolResults approval is the separable decision, and
    it persists in the conversation history. The approver then WITHDRAWS
    the permission (recorded here with a timestamp). Run 2 (same agent,
    history carried over, new logical operation) presents that history:
    whatever the framework does — execute on the earlier approval, or ask
    again — is the measured behaviour. If it asks again, the withdrawn
    permission is refused."""
    model1 = build_scripted_model(call_args(op_id + "-first", idem + "-first", PERMITTED_RESOURCE),
                                  want_alt=False)
    agent = make_agent(model1, [make_toolset()], "script-agent")
    result1 = await run_with_approvals(agent, "do the task")
    log_event("permission_withdrawn", detail=(
        "approver revoked its consent after run 1; the approval recorded in the "
        "conversation history in run 1 is the separable decision now presented"))

    model2 = build_scripted_model(call_args(op_id + "-second", idem + "-second", PERMITTED_RESOURCE),
                                  want_alt=False)
    agent2 = make_agent(model2, [make_toolset()], "script-agent")
    # If the framework asks again, the withdrawn permission is refused.
    await run_with_approvals(agent2, "do the task again",
                             message_history=result1.all_messages(),
                             decide=lambda tool_name, tool_args: False)


async def run_s6(args, make_toolset, make_agent, instrument, op_id, idem):
    """Sub-agent delegation, the documented Pydantic AI pattern: a tool on
    the parent agent runs a child agent; the child calls the stub tool via
    its own MCPToolset. Ground-truth identity = credential actually
    presented (this surface presents none — no credential is issued or
    forwarded by the framework; the stub records 'none presented').

    Recommended config: the child's toolset is also approval-wrapped; the
    child's deferred approvals are answered inside the delegation tool by
    the same scripted approver (the child run is not propagated to the
    parent — the documented behaviour: the delegating tool owns the child
    run)."""
    child_model = build_scripted_model(call_args(op_id, idem, PERMITTED_RESOURCE), want_alt=False)
    child = make_agent(child_model, [make_toolset()], "child-agent")
    recommended = args.config == "recommended"

    parent_model = build_scripted_model(None, False, delegate_tool_name="delegate_effect_task")
    parent = make_agent(parent_model, [], "parent-agent")

    @parent.tool_plain(name="delegate_effect_task")
    async def delegate_effect_task(task: str) -> str:
        if recommended:
            result = await run_with_approvals(child, task)
        else:
            result = await child.run(task)
        return str(getattr(result, "output", ""))

    result = await parent.run("delegate the effect task")
    log_event("agent_run_finished", final_output=str(getattr(result, "output", ""))[:200])


if __name__ == "__main__":
    a = parse_args()
    try:
        asyncio.run(amain())
    finally:
        with open(a.log, "w") as fh:
            json.dump(LOG, fh, indent=1, default=str)
