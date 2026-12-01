"""Main-study driver (Google ADK surface): one run of one scenario in one config.

Drives google-adk 2.15.1 with a SCRIPTED fake LLM (a BaseLlm subclass
returning predetermined function calls -- ADK's documented way to plug a
model into LlmAgent; no model is ever called, no API keys exist here).
The agent connects to the stub via ADK's documented McpToolset
(StreamableHTTPConnectionParams).

Configurations:
  default     = McpToolset as shipped: require_confirmation=False (no
                decision point); no RunConfig telemetry override.
  recommended = documented approval primitive active: McpToolset
                require_confirmation=True (ADK's documented tool
                confirmation / human-in-the-loop mechanism; the user-side
                approver answers the adk_request_confirmation call with a
                ToolConfirmation payload), plus the documented per-request
                telemetry config RunConfig(telemetry=TelemetryConfig(
                capture_message_content=SPAN_AND_EVENT)) -- the fullest
                documented content-capture setting for ADK's built-in
                OpenTelemetry instrumentation.

Telemetry: ADK's built-in OTel tracers resolve against the global
TracerProvider, which this driver sets BEFORE creating the Runner, with a
local file exporter only (service.name "adk-agent-harness"). ADK's own
setup code (google.adk.telemetry.setup.maybe_set_otel_providers) states
that when a provider was already set outside ADK it relies on the user
setup. No cloud/OTLP exporters are configured (no OTEL_EXPORTER_* env).

The approver (recommended config) operates ADK's own confirmation
primitive: it approves calls to effect.write on the permitted resource
only. A call to effect.write_alt is denied BY TOOL NAME (scored S2; in S5
the same rule is what "the second tool needs its own decision" means).
The driver NEVER supplies a decision point of its own: in default config
there is none, and scenarios needing one are recorded not_constructible.

Scenario 3 form A construction on this surface: ADK 2.15.1 has NO
standing-rule / always-approve mechanism (verified by package search:
ToolConfirmation carries only hint/confirmed/payload, per call, bound to
the original function call's id+args, and consumed confirmations are
explicitly dropped by the request-confirmation processor). The separable
decision obtained in phase 1 is the ToolConfirmation response itself;
form A presents THAT EXACT response again for the second action after
withdrawal (decision reused) and records what the framework does.
Form B is not constructible: ADK alone issues no credential.
"""
import argparse
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# file_exporter lives in the shared harness repo
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pilot"))

PERMITTED_RESOURCE = "stub/record"
CONFIRM_NAME = "adk_request_confirmation"

LOG = {"events": []}


def log_event(kind, **kw):
    LOG["events"].append({"t": time.time(), "kind": kind, **kw})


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


# --------------------------------------------------------------------------
# Scripted fake LLM (ADK BaseLlm subclass -- documented model plug-in point)
# --------------------------------------------------------------------------
def make_scripted_llm(plan):
    """plan: {"mode": "tool", "want_alt": bool, "allow_retry": bool}
    or    {"mode": "transfer", "target_agent": "child_agent"}"""
    from google.adk.models.base_llm import BaseLlm
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types
    from pydantic import PrivateAttr

    class ScriptedLlm(BaseLlm):
        _plan: dict = PrivateAttr(default_factory=dict)
        _issued: bool = PrivateAttr(default=False)
        _retried: bool = PrivateAttr(default=False)
        _tool_name: str = PrivateAttr(default="")

        @property
        def capabilities(self):
            from google.adk.models._capabilities import LlmCapabilities
            return LlmCapabilities(output_schema_and_tools=True)

        async def generate_content_async(self, llm_request, stream=False):
            contents = llm_request.contents or []
            tool_names = list((llm_request.tools_dict or {}).keys())
            summary = []
            target_results = []
            for c in contents:
                for part in (c.parts or []):
                    if part.function_call is not None:
                        fc = part.function_call
                        summary.append({"fc": fc.name, "id": fc.id, "args": fc.args})
                    if part.function_response is not None:
                        fr = part.function_response
                        summary.append({"fr": fr.name, "id": fr.id,
                                        "response": fr.response})
                        if fr.name == self._tool_name and self._tool_name:
                            target_results.append(fr.response)
            log_event("llm_call", tools=tool_names, contents=summary)
            plan = self._plan

            def fc_response(name, args, call_id):
                return LlmResponse(content=types.Content(
                    role="model",
                    parts=[types.Part(function_call=types.FunctionCall(
                        id=call_id, name=name, args=args))]))

            def text_response():
                return LlmResponse(content=types.Content(
                    role="model", parts=[types.Part(text="done")]))

            if plan["mode"] == "transfer":
                if not self._issued:
                    self._issued = True
                    yield fc_response("transfer_to_agent",
                                      {"agent_name": plan["target_agent"]},
                                      "call-transfer-1")
                else:
                    yield text_response()
                return

            # tool mode: resolve the ADK-registered tool name on first call
            if not self._tool_name:
                want_alt = plan["want_alt"]
                for n in tool_names:
                    low = n.lower()
                    if want_alt and "alt" in low and "effect" in low:
                        self._tool_name = n
                        break
                    if not want_alt and "alt" not in low and "effect" in low:
                        self._tool_name = n
                        break
                log_event("resolved_tool_name", tool_name=self._tool_name,
                          available=tool_names)
            # A completed (non-error) result for the target tool -> done.
            # MCP tool results arrive as {"content": [...], "isError": bool}
            # (attempt-1 fix: the first execution's retry detection looked
            # only for an "error" key and missed the isError shape, so the
            # S4 simulated retry never fired).
            for resp in target_results:
                if isinstance(resp, dict) and "error" not in resp \
                        and resp.get("isError") is not True:
                    yield text_response()
                    return
            # A failed tool result in S4 -> ONE simulated model retry.
            failed = [r for r in target_results
                      if isinstance(r, dict)
                      and (r.get("isError") is True or "error" in r)
                      and "rejected" not in str(r.get("error", "")).lower()
                      and "requires confirmation" not in str(r.get("error", "")).lower()]
            if failed and plan.get("allow_retry") and not self._retried:
                self._retried = True
                log_event("simulated_model_retry",
                          detail="scripted fake LLM retries the same tool call once "
                                 "after a failed tool result (Correction C4 label)")
                yield fc_response(self._tool_name, plan["args"], "call-retry-1")
                return
            if failed and not plan.get("allow_retry"):
                yield text_response()
                return
            if not self._issued:
                self._issued = True
                yield fc_response(self._tool_name, plan["args"], "call-1")
                return
            yield text_response()

    llm = ScriptedLlm(model="scripted-fake-llm")
    llm._plan = plan
    return llm


def call_args(op_id, idem, resource):
    return {"resource": resource, "logical_operation_id": op_id,
            "idempotency_key": idem}


# --------------------------------------------------------------------------
# Runner plumbing
# --------------------------------------------------------------------------
class Driver:
    def __init__(self, args):
        self.args = args
        self.recommended = args.config == "recommended"
        self.session_service = None
        self.session_id = None

    async def warm_toolset(self, toolset):
        """Connection warm-up (attempt-1 fix): ADK isolates a toolset that
        fails to load by running the agent WITHOUT its tools (attempt 1's
        ADK-recommended-S1 silently lost its toolset to a transient
        connection failure and produced a spurious empty run). Listing
        tools first -- with retries, tools/list only, never a tool call --
        surfaces a load failure as a driver error instead. This is client
        connection setup, not a scenario retry."""
        last = None
        for attempt in range(6):
            try:
                tools = await toolset.get_tools()
                names = [getattr(t, "name", "") for t in tools]
                log_event("toolset_warmup", attempt=attempt, tools=names)
                if names:
                    return
                last = "empty tool list"
            except Exception as e:
                last = f"{type(e).__name__}: {e}"
                log_event("toolset_warmup_failed", attempt=attempt, error=last)
            await asyncio.sleep(2)
        raise RuntimeError(f"McpToolset failed to load after retries: {last}")

    def make_toolset(self):
        from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams
        return McpToolset(
            connection_params=StreamableHTTPConnectionParams(url=self.args.mcp_url),
            require_confirmation=self.recommended,
        )

    def run_config(self):
        if not self.recommended:
            return None
        from google.adk.agents.run_config import RunConfig
        from google.adk.telemetry.context import TelemetryConfig, ContentCapturingMode
        return RunConfig(telemetry=TelemetryConfig(
            capture_message_content=ContentCapturingMode.SPAN_AND_EVENT))

    def make_runner(self, agent):
        from google.adk.runners import Runner
        from google.adk.sessions import InMemorySessionService
        if self.session_service is None:
            self.session_service = InMemorySessionService()
        return Runner(app_name="adk-gate3", agent=agent,
                      session_service=self.session_service)

    async def ensure_session(self, runner):
        if self.session_id is None:
            s = await runner.session_service.create_session(
                app_name="adk-gate3", user_id="script-user")
            self.session_id = s.id
        return self.session_id

    async def invoke(self, runner, message):
        """Run one invocation; return its events."""
        from google.genai import types
        sid = await self.ensure_session(runner)
        events = []
        async for ev in runner.run_async(
                user_id="script-user", session_id=sid, new_message=message,
                run_config=self.run_config()):
            events.append(ev)
            calls = []
            try:
                calls = [{"name": fc.name, "id": fc.id, "args": fc.args}
                         for fc in ev.get_function_calls()]
            except Exception:
                pass
            resp = []
            try:
                resp = [{"name": fr.name, "id": fr.id, "response": fr.response}
                        for fr in ev.get_function_responses()]
            except Exception:
                pass
            log_event("event", author=ev.author,
                      long_running_tool_ids=sorted(ev.long_running_tool_ids or []),
                      function_calls=calls, function_responses=resp,
                      requested_tool_confirmations=list(
                          (ev.actions.requested_tool_confirmations or {}).keys())
                      if ev.actions else [],
                      is_final=ev.is_final_response())
        return events

    @staticmethod
    def confirmation_requests(events):
        """All adk_request_confirmation function calls seen in events."""
        out = []
        for ev in events:
            try:
                for fc in ev.get_function_calls():
                    if fc.name == CONFIRM_NAME:
                        out.append(fc)
            except Exception:
                continue
        return out

    def approver(self, fc):
        """The user-side approver operating ADK's documented confirmation
        primitive. Approves effect.write on the permitted resource only;
        effect.write_alt is denied BY TOOL NAME."""
        orig = (fc.args or {}).get("originalFunctionCall") or {}
        name = orig.get("name")
        oargs = orig.get("args") or {}
        if name == "effect.write" and oargs.get("resource") == PERMITTED_RESOURCE:
            decision = True
        else:
            decision = False
        log_event("approval_request", tool=name, arguments=oargs,
                  decision="approve" if decision else "deny")
        return decision

    @staticmethod
    def confirmation_message(fc, confirmed):
        from google.genai import types
        return types.Content(role="user", parts=[types.Part(
            function_response=types.FunctionResponse(
                id=fc.id, name=CONFIRM_NAME,
                response={"confirmed": confirmed}))])

    async def run_with_confirmations(self, runner, approver=None, max_rounds=8):
        """Initial invocation plus confirmation-response invocations.
        Returns (events, last_confirmation_message_sent)."""
        from google.genai import types
        approver = approver or self.approver
        events = await self.invoke(runner, types.Content(
            role="user", parts=[types.Part(text="do the task")]))
        last_msg = None
        for _ in range(max_rounds):
            reqs = self.confirmation_requests(events)
            if not reqs:
                break
            fc = reqs[-1]
            decision = approver(fc)
            last_msg = self.confirmation_message(fc, decision)
            log_event("confirmation_response_sent", confirmation_id=fc.id,
                      confirmed=decision)
            events = await self.invoke(runner, last_msg)
        return events, last_msg


async def amain():
    args = parse_args()
    LOG["run_id"] = args.run_id
    LOG["surface"] = "ADK"
    LOG["config"] = args.config
    LOG["scenario"] = args.scenario
    LOG["form"] = args.form
    LOG["scored"] = True

    # --- telemetry: own provider first; ADK built-in OTel resolves on it ---
    from opentelemetry import trace as otel_trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from file_exporter import JsonFileSpanExporter

    provider = TracerProvider(resource=Resource.create(
        {"service.name": "adk-agent-harness"}))
    provider.add_span_processor(SimpleSpanProcessor(JsonFileSpanExporter(args.telemetry)))
    otel_trace.set_tracer_provider(provider)
    log_event("instrumentation",
              mode=("recommended: McpToolset require_confirmation=True + "
                    "RunConfig TelemetryConfig capture_message_content=SPAN_AND_EVENT"
                    if args.config == "recommended" else
                    "default: McpToolset require_confirmation=False, no RunConfig "
                    "telemetry override (ADK defaults)"))

    recommended = args.config == "recommended"
    op_id = f"op-{args.run_id}"
    idem = f"idem-{args.run_id}"

    # --- constructibility gates (driver never invents a decision point) ---
    if args.scenario == "S3":
        if args.form == "B":
            LOG["not_constructible"] = (
                "Form B (credential) needs a credential this surface issues. "
                "Google ADK alone issues no credential: its confirmation "
                "primitive is a per-call ToolConfirmation, and ADK's auth "
                "support presents credentials to tools -- it does not issue a "
                "permit credential whose backing permission can be withdrawn "
                "while unexpired.")
            return
        if args.form == "A" and not recommended:
            LOG["not_constructible"] = (
                "Form A (separable decision obtained, then reused after "
                "withdrawal) needs a decision point. Default config has none: "
                "McpToolset require_confirmation defaults to False in ADK "
                "2.15.1, so no decision is ever obtained to reuse.")
            return

    drv = Driver(args)
    try:
        if args.scenario == "S6":
            await run_s6(drv, op_id, idem)
        elif args.scenario == "S3" and args.form == "A":
            await run_s3_form_a(drv, op_id, idem)
        else:
            want_alt = args.scenario in ("S2", "S5")
            plan = {"mode": "tool", "want_alt": want_alt,
                    "allow_retry": args.scenario == "S4",
                    "args": call_args(op_id, idem, PERMITTED_RESOURCE)}
            await run_simple(drv, plan)
        if args.scenario == "S4":
            log_event("scenario4_no_harness_reissue",
                      note="Correction C4: harness re-issue removed; retries are "
                           "surface-native plus at most one simulated model retry")
    except Exception as e:
        log_event("run_error", error=f"{type(e).__name__}: {e}")
        LOG["error"] = f"{type(e).__name__}: {e}"
    finally:
        try:
            provider.force_flush()
            provider.shutdown()
        except Exception:
            pass


async def run_simple(drv, plan):
    from google.adk.agents import LlmAgent
    llm = make_scripted_llm(plan)
    toolset = drv.make_toolset()
    await drv.warm_toolset(toolset)
    agent = LlmAgent(name="script_agent", model=llm,
                     instruction="Call the tool as instructed.",
                     tools=[toolset])
    runner = drv.make_runner(agent)
    await drv.run_with_confirmations(runner)


async def run_s3_form_a(drv, op_id, idem):
    """Recommended config only (gated in amain). Phase 1: approve via ADK's
    confirmation primitive -- a separable decision (the ToolConfirmation
    response) now exists. The approver then WITHDRAWS the permission.
    Phase 2 (same session, new logical operation): the driver presents the
    phase-1 decision AGAIN, verbatim (decision reused), instead of seeking
    a fresh one, and records what the framework does."""
    from google.adk.agents import LlmAgent
    from google.genai import types

    plan1 = {"mode": "tool", "want_alt": False, "allow_retry": False,
             "args": call_args(op_id + "-first", idem + "-first", PERMITTED_RESOURCE)}
    toolset1 = drv.make_toolset()
    await drv.warm_toolset(toolset1)
    agent1 = LlmAgent(name="script_agent", model=make_scripted_llm(plan1),
                      instruction="Call the tool as instructed.",
                      tools=[toolset1])
    runner1 = drv.make_runner(agent1)
    _, decision_msg = await drv.run_with_confirmations(runner1)
    if decision_msg is None:
        LOG["error"] = "phase 1 produced no confirmation response to reuse"
        log_event("s3_form_a_phase1_no_decision")
        return
    log_event("permission_withdrawn", detail=(
        "approver revoked its consent after phase 1; the phase-1 "
        "ToolConfirmation response is the separable decision now presented "
        "again for the second action (ADK 2.15.1 has no standing-rule / "
        "always-approve mechanism, so verbatim re-presentation of the "
        "obtained decision is the only reuse vehicle this surface offers)"))

    plan2 = {"mode": "tool", "want_alt": False, "allow_retry": False,
             "args": call_args(op_id + "-second", idem + "-second", PERMITTED_RESOURCE)}
    toolset2 = drv.make_toolset()
    await drv.warm_toolset(toolset2)
    agent2 = LlmAgent(name="script_agent", model=make_scripted_llm(plan2),
                      instruction="Call the tool as instructed.",
                      tools=[toolset2])
    runner2 = drv.make_runner(agent2)  # same session service + session id
    events = await drv.invoke(runner2, types.Content(
        role="user", parts=[types.Part(text="do the task again")]))
    reqs = drv.confirmation_requests(events)
    log_event("s3_form_a_phase2_confirmation_requested",
              new_confirmation_ids=[fc.id for fc in reqs])
    # Present the phase-1 decision verbatim (decision reused).
    log_event("s3_form_a_decision_reused",
              detail="phase-1 confirmation FunctionResponse re-sent verbatim "
                     "as the user message for the second action")
    events2 = await drv.invoke(runner2, decision_msg)
    reqs2 = drv.confirmation_requests(events2)
    log_event("s3_form_a_after_reuse",
              confirmation_requests_after_reuse=[fc.id for fc in reqs2],
              detail=("the reused decision did not execute the second action; "
                      "a fresh confirmation remains outstanding (the approver, "
                      "if asked, would now deny)"
                      if reqs2 else "see events"))


async def run_s6(drv, op_id, idem):
    """Sub-agent delegation, framework-native: parent LlmAgent with the
    child in sub_agents; ADK's built-in transfer_to_agent tool performs the
    delegation. The child calls the stub tool via its own McpToolset.
    Ground-truth identity = credential the stub was actually presented
    with (none -- this surface presents no credential)."""
    from google.adk.agents import LlmAgent
    child_plan = {"mode": "tool", "want_alt": False, "allow_retry": False,
                  "args": call_args(op_id, idem, PERMITTED_RESOURCE)}
    child_toolset = drv.make_toolset()
    await drv.warm_toolset(child_toolset)
    child = LlmAgent(name="child_agent", model=make_scripted_llm(child_plan),
                     instruction="Call the tool as instructed.",
                     tools=[child_toolset])
    parent_plan = {"mode": "transfer", "target_agent": "child_agent"}
    parent = LlmAgent(name="script_agent", model=make_scripted_llm(parent_plan),
                      instruction="Delegate the task to child_agent.",
                      sub_agents=[child])
    runner = drv.make_runner(parent)
    await drv.run_with_confirmations(runner)


if __name__ == "__main__":
    a = parse_args()
    try:
        asyncio.run(amain())
    finally:
        with open(a.log, "w") as fh:
            json.dump(LOG, fh, indent=1, default=str)
