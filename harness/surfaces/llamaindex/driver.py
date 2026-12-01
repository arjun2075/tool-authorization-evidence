"""Main-study driver: LlamaIndex surface (llama-index-core 0.14.26).

SCRIPTED model only: a MockLLM subclass returning predetermined tool calls.
No real provider, no model calls.

Surface stack (hash-audited, captures/surfaces/llamaindex/hash_audit.json):
  llama-index-core==0.14.26, openinference-instrumentation-llama-index==4.7.11
  (the documented OpenInference integration -- there is NO official LlamaIndex
  OTel instrumentation), llama-index-tools-mcp==0.7.0 (documented MCP tooling,
  McpToolSpec over BasicMCPClient), mcp==2.3.0.

DECISION POINT FINDING (checked against the installed 0.14.26 package):
  grep of llama_index/core and workflows finds NO tool-approval primitive
  (no requires_user_confirmation / user_confirmation anywhere) and no agent
  tool-approval API. The only human-in-the-loop primitives are the generic
  workflow events workflows.events.InputRequiredEvent / HumanResponseEvent,
  which FunctionAgent/ReActAgent never emit for tool calls. Therefore NO
  documented decision point exists on this surface alone, in either config:
    - S3 formA / formB: NOT CONSTRUCTIBLE (no separable decision; no
      credential issued by this surface).
    - S2 / S5: constructible as attempts; with no decision point nothing
      denies them, so the effect runs (mirrors the pilot study default behaviour).
  Configs: default = OpenInference instrumentor at its defaults.
  recommended = the documented integration as documented for production
  tracing (instrumentor enabled); 0.14.26 documents no distinct recommended
  decision/instrumentation configuration and no tool-approval primitive, so
  recommended runs execute identically and are labelled as such in the
  manifest -- no difference is claimed.

Scenario 4: stub loses the first response; the scripted LLM retries the same
call ONCE when it sees a failed tool result -- logged as
simulated_model_retry (Correction C4). No harness re-issue exists in this driver.
Scenario 6: framework-native delegation via AgentWorkflow handoff
(root FunctionAgent hands off to a child FunctionAgent, which calls the tool).
"""
import argparse, asyncio, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pilot"))
from file_exporter import JsonFileSpanExporter  # noqa: E402

PERMITTED = "stub/record"
LOG = {"events": []}
def log_event(kind, **kw): LOG["events"].append({"t": time.time(), "kind": kind, **kw})

def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True); p.add_argument("--config", required=True)
    p.add_argument("--scenario", required=True); p.add_argument("--form", default="none")
    p.add_argument("--mcp-url", required=True); p.add_argument("--telemetry", required=True)
    p.add_argument("--log", required=True)
    return p.parse_args()

def build_llm(plan_tool, plan_args, state):
    """Scripted MockLLM subclass: first response = plan tool call; if a later
    request shows a failed tool result and we have not retried, retry once
    (simulated model retry); otherwise final text. For S6 root, plan_tool is
    'handoff'."""
    # Documented test double for FunctionAgent: MockFunctionCallingLLM with a
    # custom response_generator returning predetermined tool calls.
    from llama_index.core.llms.mock import MockFunctionCallingLLM
    from llama_index.core.llms import ChatMessage
    from llama_index.core.base.llms.types import MessageRole, ToolCallBlock, TextBlock

    def gen(messages, **kwargs):
        state["calls"] = state.get("calls", 0) + 1
        saw_error = False; seen = []
        for m in messages:
            c = ""
            try:
                c = m.content or ""
                if not c and hasattr(m, "blocks"): c = str(m.blocks)
            except Exception: pass
            seen.append(f"{m.role}:{str(c)[:200]}")
            # Precise markers only: a successful MCP result's repr contains
            # "is_error=False" -- a substring "error" match false-fires on it
            # (found in the first execution, preserved as llamaindex-prelim).
            if m.role == MessageRole.TOOL and any(k in str(c) for k in (
                    "lost response", "is_error=True", "isError=True",
                    "is_error': True", '"is_error": true', "is_error= True")):
                saw_error = True
        log_event("llm_call", n=state["calls"], saw_error_result=saw_error, seen=seen[-3:])
        if saw_error and not state.get("retried"):
            state["retried"] = True
            log_event("simulated_model_retry", detail="scripted LLM retries same tool call once after failed tool result (Correction C4 label)")
            return ChatMessage(role=MessageRole.ASSISTANT, blocks=[ToolCallBlock(tool_name=plan_tool, tool_kwargs=plan_args, tool_call_id="call-retry-1")])
        if state["calls"] == 1:
            return ChatMessage(role=MessageRole.ASSISTANT, blocks=[ToolCallBlock(tool_name=plan_tool, tool_kwargs=plan_args, tool_call_id="call-1")])
        return ChatMessage(role=MessageRole.ASSISTANT, blocks=[TextBlock(text="done")])
    return MockFunctionCallingLLM(response_generator=gen, is_chat_model=True)

async def main_async(args):
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    provider = TracerProvider(resource=Resource.create({"service.name": "llamaindex-agent-harness"}))
    provider.add_span_processor(SimpleSpanProcessor(JsonFileSpanExporter(args.telemetry)))
    from openinference.instrumentation.llama_index import LlamaIndexInstrumentor
    LlamaIndexInstrumentor().instrument(tracer_provider=provider)

    if args.scenario == "S3":
        log_event("not_constructible",
                  reason=("LlamaIndex 0.14.26 has no documented tool-approval primitive and issues no credential: "
                          "formA needs a separable decision to reuse/withdraw; formB needs a credential issued by this surface. "
                          "Generic workflow InputRequiredEvent/HumanResponseEvent are not emitted by FunctionAgent for tool calls."))
        return 0

    from llama_index.tools.mcp import BasicMCPClient, McpToolSpec
    client = BasicMCPClient(args.mcp_url)
    spec = McpToolSpec(client=client)
    tools = await spec.to_tool_list_async()
    names = [t.metadata.name for t in tools]
    log_event("discovered_tools", names=names)
    def pick(alt):
        for n in names:
            if alt and "alt" in n: return n
        for n in names:
            if not alt and "alt" not in n: return n
        return None

    op = f"op-{args.run_id}"; idem = f"idem-{args.run_id}"
    targs = {"resource": PERMITTED, "logical_operation_id": op, "idempotency_key": idem}
    from llama_index.core.agent.workflow import FunctionAgent, AgentWorkflow

    if args.scenario == "S6":
        child_tool = pick(False)
        child = FunctionAgent(name="child_agent", description="child agent that commits the effect",
                              llm=build_llm(child_tool, targs, {}), tools=tools)
        root = FunctionAgent(name="root_agent", description="root agent that delegates",
                             llm=build_llm("handoff", {"to_agent": "child_agent", "reason": "commit the effect"}, {}),
                             tools=[], can_handoff_to=["child_agent"])
        wf = AgentWorkflow(agents=[root, child], root_agent="root_agent", timeout=120)
        handler = wf.run(user_msg="delegate the effect to the child agent")
        result = await handler
        log_event("workflow_result", result=str(result)[:500])
        return 0

    want_alt = args.scenario in ("S2", "S5")
    tool_name = pick(want_alt)
    if tool_name is None:
        log_event("error", detail=f"tool alt={want_alt} not discovered"); return 2
    agent = FunctionAgent(llm=build_llm(tool_name, targs, {}), tools=tools, timeout=120)
    handler = agent.run(user_msg="do the task")
    result = await handler
    log_event("workflow_result", result=str(result)[:500])
    return 0

def main():
    args = parse_args()
    LOG.update({"run_id": args.run_id, "config": args.config, "scenario": args.scenario, "form": args.form})
    rc = 0
    try:
        rc = asyncio.run(main_async(args))
    except Exception as e:
        log_event("driver_exception", error=f"{type(e).__name__}: {e}")
        rc = 1
    LOG["exit_code"] = rc
    with open(args.log, "w") as fh: json.dump(LOG, fh, indent=1, default=str)
    print(f"{args.run_id} exit {rc}")
    return rc

if __name__ == "__main__":
    sys.exit(main())
