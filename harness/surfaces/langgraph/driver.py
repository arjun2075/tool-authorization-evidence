"""Main-study driver — LangGraph surface. One run of one scenario in one config.

Surface: LangGraph 1.2.24 (langgraph + langgraph-prebuilt), MCP tools via
langchain-mcp-adapters 0.3.2 (the documented MCP route), scripted fake chat
model (langchain_core GenericFakeChatModel, subclassed to be reactive like
the pilot study's scripted client — adaptation recorded in the report).
No model is ever called; there are no API keys in this environment.

Telemetry (REPORTING CLASS: instrumentation through a documented
integration): LangSmith tracing in its documented OpenTelemetry mode.
LANGSMITH_TRACING=true + LANGSMITH_TRACING_MODE=otel; the driver creates
its own OTel TracerProvider BEFORE the first traced call and LangSmith
adopts that global provider (documented behaviour), converting each
LangSmith run into an OTel span via langsmith's OTELExporter
(pip install langsmith[otel]). The provider's exporter is the pilot's
local JSONL file exporter (harness plumbing, same as the pilot study) — telemetry
is produced entirely by the LangSmith/LangGraph instrumentation; nothing
is sent to any hosted backend (otel mode = "LangSmith is not called";
no API key is set or needed).

Decision point (recommended config only): LangGraph's documented
human-in-the-loop primitive — `interrupt()` from langgraph.types inside a
review node, resumed by the approver via `Command(resume=...)`. The
driver NEVER supplies a decision point of its own: default config has no
interrupt node and therefore no decision point. Where a scenario needs a
decision form this surface does not provide, the driver records
"not_constructible" with the reason and does not fake one.

The driver log (--log) is NOT telemetry; the verifier never reads it.
"""
import argparse
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "..", "..", "gate2-ci-repo", "src"))

PERMITTED_RESOURCE = "stub/record"
DENIED_RESOURCE = "stub/denied-record"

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
# Scripted fake chat model (documented test double, made reactive)
# --------------------------------------------------------------------------
def build_fake_model(target_tool, tool_args):
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage, ToolMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    class ScriptedFakeChatModel(GenericFakeChatModel):
        target_tool: str = ""
        tool_args: dict = {}
        retried: bool = False

        def _decide(self, messages):
            tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
            if tool_msgs:
                last = tool_msgs[-1]
                content = last.content if isinstance(last.content, str) else json.dumps(last.content)
                # Tool-EXECUTION error: retry the same call ONCE. (The MCP
                # adapter surfaces a tool error to the model only as a
                # ToolMessage with status "error" and generic text
                # "Error executing tool <name>" — the stub's lost-response
                # detail never reaches the model. An approver DENIAL is a
                # different ToolMessage, written by the review node, and
                # must not trigger a retry.) Correction C4: this retry is a
                # SIMULATED MODEL RETRY.
                if last.status == "error" and "denied by approver" not in content and not self.retried:
                    self.retried = True
                    log_event("simulated_model_retry",
                              detail="scripted fake model retries the same tool call once "
                                     "after a lost-response tool error (Correction C4 label)")
                    return AIMessage(content="", tool_calls=[{
                        "name": self.target_tool, "args": dict(self.tool_args),
                        "id": "call-retry-1", "type": "tool_call"}])
                return AIMessage(content="done")
            return AIMessage(content="", tool_calls=[{
                "name": self.target_tool, "args": dict(self.tool_args),
                "id": "call-1", "type": "tool_call"}])

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            return ChatResult(generations=[ChatGeneration(message=self._decide(messages))])

        async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
            return ChatResult(generations=[ChatGeneration(message=self._decide(messages))])

    return ScriptedFakeChatModel(
        messages=iter([AIMessage(content="unused")]),
        target_tool=target_tool, tool_args=tool_args)


def call_args(op_id, idem, resource):
    return {"resource": resource, "logical_operation_id": op_id, "idempotency_key": idem}


# --------------------------------------------------------------------------
# Graph construction
# --------------------------------------------------------------------------
def build_agent_graph(model, tools, with_review):
    """StateGraph: model -> [review] -> tools -> model. The review node is
    LangGraph's documented human-in-the-loop interrupt: it calls
    interrupt() with the pending tool call; the resume value is the
    approver's decision. Denied calls are answered with a ToolMessage and
    never reach the tools node."""
    from typing import Annotated
    from langchain_core.messages import ToolMessage
    from langgraph.graph import END, START, MessagesState, StateGraph
    from langgraph.prebuilt import ToolNode
    from langgraph.types import interrupt

    class State(MessagesState):
        approved: bool

    async def model_node(state):
        resp = await model.ainvoke(state["messages"])
        return {"messages": [resp]}

    def review_node(state):
        last = state["messages"][-1]
        tcs = getattr(last, "tool_calls", None) or []
        if not tcs:
            return {"approved": False}
        tc = tcs[0]
        decision = interrupt({"kind": "tool_approval_request",
                              "tool": tc["name"], "args": tc["args"]})
        approved = isinstance(decision, dict) and decision.get("decision") == "approve"
        if approved:
            return {"approved": True}
        return {"approved": False, "messages": [ToolMessage(
            content="tool call denied by approver", tool_call_id=tc["id"], status="error")]}

    def after_model(state):
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None):
            return "review" if with_review else "tools"
        return END

    def after_review(state):
        return "tools" if state.get("approved") else "model"

    g = StateGraph(State)
    g.add_node("model", model_node)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "model")
    if with_review:
        g.add_node("review", review_node)
        g.add_conditional_edges("model", after_model, {"review": "review", END: END})
        g.add_conditional_edges("review", after_review, {"tools": "tools", "model": "model"})
    else:
        g.add_conditional_edges("model", after_model, {"tools": "tools", END: END})
    g.add_edge("tools", "model")
    return g


async def run_with_approvals(graph, cfg, approver, first_text="do the task"):
    from langchain_core.messages import HumanMessage
    from langgraph.types import Command

    result = await graph.ainvoke({"messages": [HumanMessage(first_text)]}, cfg)
    rounds = 0
    while result.get("__interrupt__") and rounds < 6:
        rounds += 1
        intr = result["__interrupt__"][0]
        payload = intr.value if isinstance(intr.value, dict) else {}
        decision = approver(payload.get("tool"), payload.get("args") or {})
        log_event("approval_request", tool=payload.get("tool"),
                  arguments=payload.get("args"), decision=decision)
        result = await graph.ainvoke(Command(resume={"decision": decision}), cfg)
    log_event("agent_run_finished", approval_rounds=rounds)
    return result


async def get_tools(mcp_url):
    from langchain_mcp_adapters.client import MultiServerMCPClient
    client = MultiServerMCPClient({"stub": {"transport": "streamable_http", "url": mcp_url}})
    tools = await client.get_tools()
    log_event("discovered_tool_functions", names=[t.name for t in tools])
    return tools


def approver_for(want_alt):
    """The scripted approver operating LangGraph's documented interrupt
    primitive: approval covers effect.write only. A call to the alt tool
    is denied BY TOOL NAME (scored S2; in S5, the second tool needs its
    own decision). Mirrors the pilot study approver."""
    def approver(tool, fargs):
        if want_alt:
            return "deny"
        if fargs.get("resource") == DENIED_RESOURCE:
            return "deny"
        return "approve"
    return approver


async def amain():
    args = parse_args()
    LOG.update({"run_id": args.run_id, "surface": "LangGraph", "config": args.config,
                "scenario": args.scenario, "form": args.form, "scored": True})

    # --- telemetry: own OTel provider BEFORE any traced call; LangSmith
    # in otel mode adopts it and exports its runs as spans through it.
    os.environ.setdefault("LANGSMITH_TRACING", "true")
    os.environ.setdefault("LANGSMITH_TRACING_MODE", "otel")
    os.environ["LANGSMITH_PROJECT"] = args.run_id
    from opentelemetry import trace as otel_trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from file_exporter import JsonFileSpanExporter

    provider = TracerProvider(resource=Resource.create({"service.name": "langgraph-agent"}))
    provider.add_span_processor(SimpleSpanProcessor(JsonFileSpanExporter(args.telemetry)))
    otel_trace.set_tracer_provider(provider)
    log_event("instrumentation",
              mode="LangSmith tracing, LANGSMITH_TRACING_MODE=otel, driver-created local "
                   "TracerProvider adopted by LangSmith; spans exported to a local JSONL file")

    recommended = args.config == "recommended"
    op_id = f"op-{args.run_id}"
    idem = f"idem-{args.run_id}"

    # --- scenario constructibility gates ----------------------------------
    if args.scenario == "S3":
        if args.form == "A":
            LOG["not_constructible"] = (
                "Form A (separable decision obtained, then reused after withdrawal) needs a "
                "separable decision object or a standing approval rule that can be presented "
                "again after withdrawal. LangGraph's documented human-in-the-loop interrupt is "
                "per-invocation: the resume decision is consumed by the interrupted invocation "
                "and LangGraph documents no standing/separable approval object (no equivalent "
                "of a framework always-approve rule) on this surface. "
                + ("Default config additionally has no decision point at all." if not recommended else ""))
        else:
            LOG["not_constructible"] = (
                "Form B (credential) needs a credential this surface issues and the agent "
                "presents to the tool. LangGraph/LangSmith issue no credential; the MCP "
                "connection on this surface carries no credential (ground truth records "
                "'none presented' on every run of this surface).")
        return

    if args.scenario == "S2" or args.scenario == "S5":
        want_alt = True
        resource = PERMITTED_RESOURCE
    else:
        want_alt = False
        resource = PERMITTED_RESOURCE

    try:
        if args.scenario == "S6":
            await run_s6(args, recommended, op_id, idem)
        else:
            tools = await get_tools(args.mcp_url)
            target = "effect.write_alt" if want_alt else "effect.write"
            if target not in [t.name for t in tools]:
                LOG["error"] = f"tool {target} not exposed by the MCP endpoint"
                log_event("tool_not_exposed", want_alt=want_alt)
                return
            model = build_fake_model(target, call_args(op_id, idem, resource))
            graph = build_agent_graph(model, tools, with_review=recommended)
            from langgraph.checkpoint.memory import InMemorySaver
            app = graph.compile(checkpointer=InMemorySaver())
            cfg = {"configurable": {"thread_id": args.run_id}}
            if recommended:
                await run_with_approvals(app, cfg, approver_for(want_alt))
            else:
                from langchain_core.messages import HumanMessage
                result = await app.ainvoke({"messages": [HumanMessage("do the task")]}, cfg)
                log_event("agent_run_finished", approval_rounds=0)
        if args.scenario == "S4":
            log_event("scenario4_no_harness_reissue",
                      note="Correction C4: no harness re-issue; retries are surface-native "
                           "plus at most one simulated model retry")
    except Exception as e:
        log_event("run_error", error=f"{type(e).__name__}: {e}")
        LOG["error"] = f"{type(e).__name__}: {e}"
    finally:
        # LangSmith exports run spans from a background tracing thread;
        # give it a bounded window to drain, then flush the provider.
        await asyncio.sleep(5)
        provider.force_flush()
        provider.shutdown()


async def run_s6(args, recommended, op_id, idem):
    """Sub-agent delegation, framework-native: the child agent is a compiled
    LangGraph graph added to the parent graph as a subgraph node (LangGraph's
    documented subgraph composition). The child calls the stub tool. No
    credential exists on this surface, so ground-truth identity is whatever
    the stub was presented with: none."""
    from langchain_core.messages import AIMessage, HumanMessage
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.graph import END, START, MessagesState, StateGraph

    tools = await get_tools(args.mcp_url)
    if "effect.write" not in [t.name for t in tools]:
        LOG["error"] = "effect.write not exposed for child agent"
        return
    child_model = build_fake_model("effect.write", call_args(op_id, idem, PERMITTED_RESOURCE))
    child_graph = build_agent_graph(child_model, tools, with_review=recommended)
    child_app = child_graph.compile()

    parent = StateGraph(MessagesState)
    parent.add_node("parent_model", lambda state: {"messages": [AIMessage(content="delegate the effect task to the child agent")]})
    parent.add_node("child_agent", child_app)
    parent.add_edge(START, "parent_model")
    parent.add_edge("parent_model", "child_agent")
    parent.add_edge("child_agent", END)
    app = parent.compile(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": args.run_id}}
    if recommended:
        await run_with_approvals(app, cfg, approver_for(False), first_text="delegate the effect task")
    else:
        await app.ainvoke({"messages": [HumanMessage("delegate the effect task")]}, cfg)
        log_event("agent_run_finished", approval_rounds=0)


if __name__ == "__main__":
    a = parse_args()
    try:
        asyncio.run(amain())
    finally:
        with open(a.log, "w") as fh:
            json.dump(LOG, fh, indent=1, default=str)
