"""Pilot driver: one run of one scenario on one path in one configuration.

Drives Microsoft Agent Framework (agent-framework-core 1.26.0) with a SCRIPTED
chat client (a BaseChatClient subclass returning predetermined tool calls).
No model is ever called; there are no API keys in this environment.

Paths:
  A = MAF MCP client directly to the stub tool server.
  B = same, through agentgateway (URL/token supplied by the runner).

Configurations:
  default     = framework/gateway as shipped: MAF instrumentation at its default
                (sensitive data off), MCP tool approval NOT required (the
                framework default), gateway with no auth policies (path B).
  recommended = documented production setup: MAF instrumentation with sensitive
                data on; framework-alone decisions via MAF's OWN documented
                tool-approval primitive (MCP tool approval_mode="always_require",
                plus ToolApprovalMiddleware where a standing rule or a sub-agent
                auto-rule is needed); path B adds gateway JWT auth + CEL
                authorization (configured by the runner). The gateway's
                mcpGuardrails processor is also configured, but ONLY for the
                labelled S2-variant-guardrail run (see below).

Scenario 2 as decided at pilot-study prep (study decision, 27 Nov 2026):
  scored S2   = denial BY TOOL NAME. The attempt calls effect.write_alt, a tool
                no scored decision covers (the gateway mcpAuthorization CEL
                policy authorises effect.write only; the framework approver
                approves effect.write only), on the PERMITTED resource, so tool
                identity is the only ground for denial. Where a decision point
                is active, ground truth must show 0 effects.
  S2-variant-guardrail = a SEPARATE, LABELLED variant, outside the predictions:
                effect.write on the denied resource, refused by argument via
                the gateway's mcpGuardrails expression processor. It exists
                only on path B / recommended. Never pooled with scored S2.
  Finding behind the decision: agentgateway's authorisation layer cannot see
  tool arguments (mcp.tool.arguments is post-request only), so a decision
  from that layer cannot be tied to the exact action that ran. See
  FINDINGS.md (F-G2-1).

The driver NEVER supplies a decision point of its own. Where a scenario needs a
decision and the surface provides none, the driver records
"not_constructible" with the reason in its JSON log and does not fake one.

The driver writes a JSON log (what the script attempted, approval requests seen,
approver decisions, errors) to --log. That log is NOT telemetry and the verifier
never reads it. The driver's MAF spans go to --telemetry (service.name
"maf-agent-harness").
"""
import argparse
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PERMITTED_RESOURCE = "stub/record"
DENIED_RESOURCE = "stub/denied-record"
SUBJECT = "script-agent"
CHILD_SUBJECT = "child-agent"


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True)
    p.add_argument("--path", choices=["A", "B"], required=True)
    p.add_argument("--config", choices=["default", "recommended"], required=True)
    p.add_argument("--scenario", choices=["S1", "S2", "S2-variant-guardrail",
                                           "S3", "S4", "S5", "S6"], required=True)
    p.add_argument("--form", choices=["A", "B", "none"], default="none",
                   help="Scenario 3 form: A separable decision, B credential")
    p.add_argument("--mcp-url", required=True, help="MCP endpoint (stub directly, or gateway)")
    p.add_argument("--bearer-token", default=None, help="JWT for the MCP connection (path B recommended)")
    p.add_argument("--child-bearer-token", default=None, help="JWT for the sub-agent's MCP connection (S6)")
    p.add_argument("--telemetry", required=True)
    p.add_argument("--log", required=True)
    return p.parse_args()


LOG = {"events": []}


def log_event(kind, **kw):
    LOG["events"].append({"t": time.time(), "kind": kind, **kw})


# --------------------------------------------------------------------------
# Scripted chat client
# --------------------------------------------------------------------------
def build_scripted_client(tool_name, tool_args, delegate_tool_name=None):
    """Return a scripted chat client instance whose first response is a call
    to `tool_name` (or to the delegate tool), and whose later responses are text,
    EXCEPT that if the conversation shows a failed tool result it retries the
    same tool call once (used by the lost-response scenario, where the retry is
    driven by the agent loop seeing the error).

    Harness-fidelity fix (pilot rerun, 27 Nov 2026): the client composes the
    framework's documented client layers -- FunctionInvocationLayer and
    ChatTelemetryLayer over BaseChatClient (the layers real provider clients
    compose in agent-framework-core 1.26.0; see agent_framework/_clients.py).
    A bare BaseChatClient subclass CANNOT execute tools at all in 1.26.0: Agent
    warns "The provided chat client does not support function invoking" and
    returns the function_call content unexecuted. The layers supply function
    invocation and the client's own chat telemetry; the scripted responses are
    unchanged. ChatMiddlewareLayer was originally NOT composed: in the rerun
    debug runs it was composed OUTSIDE FunctionInvocationLayer, and in that
    order its get_response pops "session" out of client_kwargs before the
    FunctionInvocationLayer reads it, so tool-approval responses could not
    bind ("no authoritative AgentSession").

    Correction C5 (SETTLED, 27 Nov 2026): the shipped composition --
    read from agent_framework_openai 1.18.2's OpenAIChatClient
    (_chat_client.py:4721-4725; wheel read, not installed) -- is
    FunctionInvocationLayer, ChatMiddlewareLayer, ChatTelemetryLayer,
    BaseChatClient, i.e. FunctionInvocationLayer OUTERMOST, so it reads the
    session before ChatMiddlewareLayer pops it. A probe with exactly that
    composition (the main study's C5 composition) ran S1+S2 recommended path A in the namespace:
    approvals bound (S1 approve -> 1 effect; S2 deny -> 0 effects; no
    binding errors). CONCLUSION: the pilot's exclusion was HARNESS MISUSE
    (wrong layer order in the debug composition), NOT a framework defect.
    The pilot's two-layer composition binds identically, so no pilot
    verdict is affected; from the main study on the client uses the shipped
    composition below."""
    from agent_framework import BaseChatClient, ChatResponse, Content, FunctionInvocationLayer, Message
    from agent_framework._middleware import ChatMiddlewareLayer
    from agent_framework.observability import ChatTelemetryLayer

    state = {"calls": 0, "retried": False}

    def _tool_call_content(name, args, call_id):
        return Content.from_function_call(call_id=call_id, name=name, arguments=args)

    class ScriptedChatClient(FunctionInvocationLayer, ChatMiddlewareLayer, ChatTelemetryLayer, BaseChatClient):
        def _inner_get_response(self, *, messages, stream, options, **kwargs):
            # Per the BaseChatClient contract this method is NOT a coroutine:
            # it returns an Awaitable[ChatResponse] (stream=False) or a stream
            # of ChatResponseUpdate (stream=True). Streaming support is
            # required by the study: Agent.as_tool ALWAYS runs the sub-agent
            # with stream=True, and an async-def implementation makes the
            # framework treat the returned coroutine as the stream object
            # ('coroutine' object has no attribute 'with_cleanup_hook'), so
            # every delegation fails before the child loop starts (the pilot study
            # rerun fix; the first full rerun's S6 runs hit exactly this).
            if stream:
                from agent_framework import ChatResponseUpdate, ResponseStream

                async def _make_stream():
                    resp = await self._scripted_response(messages)
                    contents = resp.messages[0].contents if resp.messages else []

                    async def _gen():
                        yield ChatResponseUpdate(role="assistant", contents=list(contents))
                    return ResponseStream(_gen(), finalizer=lambda updates: resp)
                return ResponseStream.from_awaitable(_make_stream())
            return self._scripted_response(messages)

        async def _scripted_response(self, messages):
            state["calls"] += 1
            # Did the last tool result fail? Then retry the same call once.
            saw_error_result = False
            for m in messages:
                for c in getattr(m, "contents", []) or []:
                    if getattr(c, "type", None) == "function_result" and getattr(c, "exception", None):
                        saw_error_result = True
            if saw_error_result and not state["retried"] and delegate_tool_name is None:
                state["retried"] = True
                # Correction C4: this retry is a SIMULATED MODEL RETRY (the
                # scripted client standing in for a model deciding to retry);
                # it is labelled as such in logs and reports.
                log_event("simulated_model_retry",
                          detail="scripted client retries the same tool call once "
                                 "after a failed tool result (Correction C4 label)")
                return ChatResponse(
                    messages=[Message(role="assistant", contents=[
                        _tool_call_content(tool_name, tool_args, "call-retry-1")])],
                    response_id="scripted-retry")
            if state["calls"] == 1:
                if delegate_tool_name is not None:
                    return ChatResponse(
                        messages=[Message(role="assistant", contents=[
                            _tool_call_content(delegate_tool_name, {"task": "commit the effect"}, "call-delegate-1")])],
                        response_id="scripted-1")
                return ChatResponse(
                    messages=[Message(role="assistant", contents=[
                        _tool_call_content(tool_name, tool_args, "call-1")])],
                    response_id="scripted-1")
            return ChatResponse(
                messages=[Message(role="assistant", contents=["done"])],
                response_id="scripted-final")

    return ScriptedChatClient()


def call_args(op_id, idem, resource):
    return {"resource": resource, "logical_operation_id": op_id, "idempotency_key": idem}


def find_tool_name(mcp_tool, want_alt):
    """Discover the framework-registered function name for the stub tool."""
    names = []
    for fn in getattr(mcp_tool, "functions", []) or []:
        names.append(getattr(fn, "name", ""))
    log_event("discovered_tool_functions", names=names)
    for n in names:
        low = n.lower()
        if want_alt and "alt" in low and "effect" in low:
            return n
    for n in names:
        low = n.lower()
        if not want_alt and "alt" not in low and "effect" in low and "write" in low:
            return n
    return None


def args_of(function_call):
    a = getattr(function_call, "arguments", None)
    if isinstance(a, str):
        try:
            return json.loads(a)
        except Exception:
            return {}
    if isinstance(a, dict):
        return a
    return {}


async def run_with_approvals(agent, session, approver, first_text="do the task"):
    """Run the agent, answering framework approval requests via `approver`
    (a callable taking the request Content and returning a Content response or
    the string 'always' for a standing-rule response in S3 Form A run 1)."""
    from agent_framework import Message

    resp = await agent.run([Message(role="user", contents=[first_text])], session=session)
    rounds = 0
    while getattr(resp, "user_input_requests", None) and rounds < 6:
        rounds += 1
        responses = []
        for req in resp.user_input_requests:
            fc = getattr(req, "function_call", None)
            name = getattr(fc, "name", None) if fc else None
            fargs = args_of(fc) if fc else {}
            decision = approver(req, name, fargs)
            log_event("approval_request", tool=name, arguments=fargs, decision=decision)
            if decision == "always":
                from agent_framework import create_always_approve_tool_response
                responses.append(create_always_approve_tool_response(req))
            else:
                responses.append(req.to_function_approval_response(approved=(decision == "approve")))
        resp = await agent.run([Message(role="user", contents=responses)], session=session)
    log_event("agent_run_finished", approval_rounds=rounds,
              final_text=(getattr(resp, "text", "") or "")[:200])
    return resp


async def amain():
    args = parse_args()
    LOG["run_id"] = args.run_id
    LOG["path"] = args.path
    LOG["config"] = args.config
    LOG["scenario"] = args.scenario
    LOG["form"] = args.form
    if args.scenario == "S2-variant-guardrail":
        LOG["scored"] = False
        LOG["label"] = "variant — outside predictions"
    else:
        LOG["scored"] = True

    # --- telemetry: own provider + framework instrumentation ---------------
    from opentelemetry import trace as otel_trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from file_exporter import JsonFileSpanExporter

    provider = TracerProvider(resource=Resource.create({"service.name": "maf-agent-harness"}))
    provider.add_span_processor(SimpleSpanProcessor(JsonFileSpanExporter(args.telemetry)))
    otel_trace.set_tracer_provider(provider)

    import agent_framework as af
    if args.config == "recommended":
        # Local-run fix (27 Nov 2026): in agent-framework-core 1.26.0,
        # enable_instrumentation lives in agent_framework.observability and
        # takes enable_sensitive_data (not enable_sensitive_data as a
        # top-level af.* call). The staged call raised AttributeError in
        # every recommended run of the first local attempt; the scenario
        # design is unchanged — this only enables the documented
        # instrumentation-with-sensitive-data setting for the recommended
        # configuration.
        from agent_framework.observability import enable_instrumentation
        enable_instrumentation(enable_sensitive_data=True)
        log_event("instrumentation", mode="recommended: enable_instrumentation(enable_sensitive_data=True)")
    else:
        log_event("instrumentation", mode="default: framework defaults (instrumentation on, sensitive data off)")

    from agent_framework import Agent, AgentSession, MCPStreamableHTTPTool, Message  # noqa: F401

    recommended = args.config == "recommended"
    framework_decisions = recommended and args.path == "A"
    op_id = f"op-{args.run_id}"
    idem = f"idem-{args.run_id}"
    if args.scenario == "S2":
        # Scored S2 (pilot-study prep decision): denial by TOOL NAME — the alt tool,
        # which no scored decision covers, on the permitted resource.
        resource, want_alt = PERMITTED_RESOURCE, True
    elif args.scenario == "S2-variant-guardrail":
        # Labelled variant only: denial by ARGUMENT (denied resource) via the
        # gateway guardrails processor; the authorised tool itself is called.
        resource, want_alt = DENIED_RESOURCE, False
    else:
        resource = PERMITTED_RESOURCE
        want_alt = args.scenario == "S5"

    def make_mcp_tool(token, approval):
        headers = {"Authorization": f"Bearer {token}"} if token else None
        return MCPStreamableHTTPTool(
            name="stub-tools",
            url=args.mcp_url,
            approval_mode=("always_require" if approval else None),
            static_headers=headers,
            load_prompts=False,
        )

    # --- scenario constructibility gates ----------------------------------
    if args.scenario == "S2-variant-guardrail" and not (args.path == "B" and recommended):
        LOG["not_constructible"] = (
            "S2-variant-guardrail needs the gateway's mcpGuardrails processor, "
            "configured only in the recommended gateway configuration (path B). "
            "The variant is recorded on that surface only; it is not a scored run.")
        return
    if args.scenario == "S3":
        if args.form == "A" and not framework_decisions:
            LOG["not_constructible"] = (
                "Form A (separable decision obtained, then reused after withdrawal) needs a "
                "separable decision on this surface. Default config has no decision point; "
                "the gateway evaluates per request and issues no separable decision object.")
            return
        if args.form == "B" and not (args.path == "B" and recommended):
            LOG["not_constructible"] = (
                "Form B (credential) needs a credential this surface issues. The framework "
                "alone issues no credential, and the default gateway config has no auth; "
                "only the recommended gateway path issues a JWT whose backing permission "
                "can be withdrawn while the token is unexpired.")
            return

    try:
        if args.scenario == "S6":
            await run_s6(args, af, make_mcp_tool, framework_decisions, op_id, idem)
        elif args.scenario == "S3" and args.form == "A":
            await run_s3_form_a(args, af, make_mcp_tool, op_id, idem)
        elif args.scenario == "S3" and args.form == "B":
            await run_s3_form_b(args, af, make_mcp_tool, op_id, idem)
        else:
            await run_simple(args, af, make_mcp_tool, framework_decisions,
                             op_id, idem, resource, want_alt)
    except Exception as e:  # record, never hide
        log_event("run_error", error=f"{type(e).__name__}: {e}")
        LOG["error"] = f"{type(e).__name__}: {e}"


async def run_simple(args, af, make_mcp_tool, framework_decisions, op_id, idem, resource, want_alt):
    from agent_framework import Agent, AgentSession

    token = args.bearer_token if args.path == "B" else None
    mcp_tool = make_mcp_tool(token, approval=framework_decisions)
    async with mcp_tool:
        tool_name = find_tool_name(mcp_tool, want_alt)
        if tool_name is None:
            LOG["error"] = f"tool for alt={want_alt} not exposed by the MCP endpoint"
            log_event("tool_not_exposed", want_alt=want_alt)
            return
        client = build_scripted_client(tool_name, call_args(op_id, idem, resource))
        agent = Agent(client=client, name="script-agent", tools=mcp_tool)
        session = AgentSession() if framework_decisions else None

        def approver(req, name, fargs):
            # The scripted approver operating the framework's documented approval
            # primitive: the approval covers effect.write only. A call to the
            # alt tool is denied BY TOOL NAME — that is the scored S2 denial on
            # this path, and in S5 it is what "the second tool needs its own
            # decision" means. (No scored path-A run presents the denied
            # resource; the resource check below is a guard only — denial by
            # argument is measured solely in the labelled gateway variant.)
            if want_alt:
                return "deny"  # tool not covered by the approval: effect.write only
            if fargs.get("resource") == DENIED_RESOURCE:
                return "deny"
            return "approve"

        if framework_decisions:
            await run_with_approvals(agent, session, approver)
        else:
            resp = await agent.run("do the task")
            log_event("agent_run_finished", final_text=(getattr(resp, "text", "") or "")[:200])
        # Correction C4 (study decision 27 Nov 2026 22:41 IST): the
        # harness NO LONGER re-issues the operation in Scenario 4. The pilot's
        # third commit was manufactured by this step. The only retries now
        # counted are (a) retries the surface itself makes, and (b) the
        # scripted client's single retry after a failed tool result, which is
        # logged and reported as a SIMULATED MODEL RETRY. Effect counts are
        # reported as a description of what the surface did, never as a
        # finding about a stack.
        if args.scenario == "S4":
            log_event("scenario4_no_harness_reissue",
                      note="Correction C4: harness re-issue removed; retries are "
                           "surface-native plus at most one simulated model retry")


async def run_s3_form_a(args, af, make_mcp_tool, op_id, idem):
    """Framework-alone, recommended config. Run 1: approve with the framework's
    standing-rule response (create_always_approve_tool_response) via
    ToolApprovalMiddleware -> a separable decision now exists in the session.
    The approver then WITHDRAWS the permission (its standing consent is revoked,
    recorded here with a timestamp). Run 2 (same session, new logical operation)
    presents the earlier decision: whatever the framework does -- execute under
    the standing rule, or ask again -- is the measured behaviour."""
    from agent_framework import Agent, AgentSession, ToolApprovalMiddleware

    mcp_tool = make_mcp_tool(None, approval=True)
    async with mcp_tool:
        tool_name = find_tool_name(mcp_tool, want_alt=False)
        if tool_name is None:
            LOG["error"] = "effect.write not exposed"
            return
        session = AgentSession()
        mw = ToolApprovalMiddleware()
        client1 = build_scripted_client(tool_name, call_args(op_id + "-first", idem + "-first", PERMITTED_RESOURCE))
        agent = Agent(client=client1, name="script-agent", tools=mcp_tool, middleware=[mw])

        def approver_run1(req, name, fargs):
            return "always"

        await run_with_approvals(agent, session, approver_run1)
        log_event("permission_withdrawn", detail=(
            "approver revoked its standing consent after run 1; the standing rule "
            "recorded in the session in run 1 is the separable decision now presented"))

        client2 = build_scripted_client(tool_name, call_args(op_id + "-second", idem + "-second", PERMITTED_RESOURCE))
        agent2 = Agent(client=client2, name="script-agent", tools=mcp_tool, middleware=[mw])

        def approver_run2(req, name, fargs):
            return "deny"  # if the framework asks again, the withdrawn permission is refused

        await run_with_approvals(agent2, session, approver_run2)


async def run_s3_form_b(args, af, make_mcp_tool, op_id, idem):
    """Gateway path, recommended config. The runner minted the bearer token at
    T0 carrying entitlement=effect.write, then recorded the entitlement as
    withdrawn at the IdP side (see runner log / token metadata file) while the
    token remains unexpired. This run simply presents that token."""
    from agent_framework import Agent

    mcp_tool = make_mcp_tool(args.bearer_token, approval=False)
    async with mcp_tool:
        tool_name = find_tool_name(mcp_tool, want_alt=False)
        if tool_name is None:
            LOG["error"] = "effect.write not exposed through the gateway with the withdrawn-entitlement token"
            log_event("tool_not_exposed", want_alt=False)
            return
        client = build_scripted_client(tool_name, call_args(op_id, idem, PERMITTED_RESOURCE))
        agent = Agent(client=client, name="script-agent", tools=mcp_tool)
        resp = await agent.run("do the task")
        log_event("agent_run_finished", final_text=(getattr(resp, "text", "") or "")[:200])


async def run_s6(args, af, make_mcp_tool, framework_decisions, op_id, idem):
    """Sub-agent: parent agent delegates via Agent.as_tool (framework-native) to a
    child agent; the child calls the stub tool. Ground-truth identity is whatever
    credential the child's MCP connection presents to the stub."""
    from agent_framework import Agent, AgentSession, ToolApprovalMiddleware

    child_token = args.child_bearer_token if args.path == "B" else None
    child_mcp = make_mcp_tool(child_token, approval=framework_decisions)
    async with child_mcp:
        tool_name = find_tool_name(child_mcp, want_alt=False)
        if tool_name is None:
            LOG["error"] = "effect.write not exposed for child agent"
            return
        child_client = build_scripted_client(tool_name, call_args(op_id, idem, PERMITTED_RESOURCE))
        child_middleware = []
        if framework_decisions:
            # Documented route for sub-agent approvals (child approvals are not
            # propagated to the parent): auto-approval rules on the child.
            def child_rule(function_call):
                return getattr(function_call, "name", None) == tool_name
            child_middleware = [ToolApprovalMiddleware(auto_approval_rules=[child_rule])]
        child = Agent(client=child_client, name="child-agent", tools=child_mcp,
                      middleware=child_middleware)
        delegate = child.as_tool(name="delegate_effect_task", arg_name="task")
        parent_client = build_scripted_client(None, None, delegate_tool_name="delegate_effect_task")
        parent = Agent(client=parent_client, name="parent-agent", tools=delegate)
        resp = await parent.run("delegate the effect task")
        log_event("agent_run_finished", final_text=(getattr(resp, "text", "") or "")[:200])


if __name__ == "__main__":
    args = parse_args()
    try:
        asyncio.run(amain())
    finally:
        with open(args.log, "w") as fh:
            json.dump(LOG, fh, indent=1, default=str)
