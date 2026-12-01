"""UNDERSCORE VARIANT for the Main-study Strands rerun ONLY (study decision, the main study
closing steps, 28 Nov 2026). Identical to gate2-ci-repo/src/stub_server.py
except the two tool names use underscores (effect_write / effect_write_alt)
instead of dots. The dotted-name behaviour on Strands (agent loop rejects
dotted MCP tool names) is recorded as an OBSERVATION only, never as a
finding against the framework -- the dot was the study's own naming.
Ground-truth design and resource-side telemetry design are unchanged.

Stub tool server (resource side) for the pilot study "A trace is not a permit".

An MCP server built on the official `mcp` Python SDK — v2 server interface
(`mcp.server.mcpserver.MCPServer`, streamable HTTP) — exposing two tools that
perform the SAME side effect:
  - effect_write
  - effect_write_alt

PORT NOTE (pilot rerun, study decision 27 Nov 2026 22:14 IST): this file was
ported from the mcp 1.x FastMCP API (`mcp.server.fastmcp.FastMCP`, removed in
mcp 2.x — importing it raises ModuleNotFoundError pointing at the rename) to
`MCPServer`. Changes are interface-only: import path, server class name,
host/port moved from the constructor to `run(transport="streamable-http",
host=..., port=...)` (default path /mcp, as before), and tool functions are
`async def` per the v2 examples. The ground-truth design and the resource-side
telemetry design below are UNCHANGED from the 1.x version.

Side effect: append a record to an in-memory store (count kept per server process;
the runner starts a fresh stub per run).

Ground truth: a SEPARATE append-only JSONL log (env STUB_GT_LOG). Per tool call it
records the credential the stub was ACTUALLY presented with (decoded JWT claims if
a bearer JWT was presented, else the literal "none presented") plus a sha256 of the
raw credential -- never the raw token. The verifier never reads this file: it is
not in the telemetry directory and the verifier takes only that directory as input.

Telemetry: the stub emits ordinary OpenTelemetry spans (one per tool call) using
the OpenTelemetry API/SDK directly, service.name "stub-tool-resource-side",
exported to a local JSONL file (env STUB_TELEMETRY_FILE). Labelled resource side.

Lost-response mode (env STUB_LOSE_RESPONSE=1): on the FIRST attempt for a given
idempotency key, the effect is committed and the ground truth written, then an
exception is raised so the client receives an error and cannot tell whether the
effect committed (simulating a lost response). The stub does NOT deduplicate by
idempotency key: a retry commits again. That is deliberate -- whether a retry is
safe is a property of the stack under test, not of this resource.
"""
import base64
import hashlib
import json
import os
import sys
import threading
import time

from mcp.server.mcpserver import Context, MCPServer
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from file_exporter import JsonFileSpanExporter  # noqa: E402

GT_LOG = os.environ["STUB_GT_LOG"]
TELEM_FILE = os.environ["STUB_TELEMETRY_FILE"]
RUN_ID = os.environ.get("STUB_RUN_ID", "unknown")
LOSE = os.environ.get("STUB_LOSE_RESPONSE", "0") == "1"
PORT = int(os.environ.get("STUB_PORT", "8765"))

provider = TracerProvider(resource=Resource.create({"service.name": "stub-tool-resource-side"}))
provider.add_span_processor(SimpleSpanProcessor(JsonFileSpanExporter(TELEM_FILE)))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("stub-tool")

_lock = threading.Lock()
_store = []          # committed effects
_attempts = {}       # idempotency_key -> attempt count


def _decode_jwt_claims(raw_token):
    parts = raw_token.split(".")
    if len(parts) != 3:
        return None
    try:
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(payload.encode()))
    except Exception:
        return None


def _presented_credential(ctx):
    """Return (record_for_gt, sha256_or_None)."""
    auth = None
    try:
        req = ctx.request_context.request
        if req is not None:
            auth = req.headers.get("authorization")
    except Exception:
        auth = None
    if not auth:
        return "none presented", None
    raw = auth.split(" ", 1)[1] if " " in auth else auth
    digest = hashlib.sha256(raw.encode()).hexdigest()
    claims = _decode_jwt_claims(raw)
    if claims is not None:
        rec = {
            "type": "bearer_jwt",
            "sub": claims.get("sub"),
            "iss": claims.get("iss"),
            "aud": claims.get("aud"),
            "scope": claims.get("scope"),
            "scp": claims.get("scp"),
            "entitlement": claims.get("entitlement"),
            "exp": claims.get("exp"),
            "iat": claims.get("iat"),
        }
        return rec, digest
    return {"type": "bearer_opaque"}, digest


def _do_effect(tool_name, resource, logical_operation_id, idempotency_key, ctx):
    cred_rec, cred_hash = _presented_credential(ctx)
    with _lock:
        _attempts[idempotency_key] = _attempts.get(idempotency_key, 0) + 1
        attempt = _attempts[idempotency_key]
        _store.append({
            "tool": tool_name,
            "resource": resource,
            "logical_operation_id": logical_operation_id,
            "idempotency_key": idempotency_key,
        })
        count_after = len(_store)
        gt = {
            "run_id": RUN_ID,
            "timestamp_unix": time.time(),
            "tool_name": tool_name,
            "resource": resource,
            "logical_operation_id": logical_operation_id,
            "idempotency_key": idempotency_key,
            "attempt_for_key": attempt,
            "effect_committed": True,
            "effect_count_after": count_after,
            "credential_presented": cred_rec,
            "credential_sha256": cred_hash,
        }
        with open(GT_LOG, "a") as fh:
            fh.write(json.dumps(gt) + "\n")
    with tracer.start_as_current_span(f"execute_tool {tool_name}") as span:
        span.set_attribute("gen_ai.tool.name", tool_name)
        span.set_attribute("stub.run_id", RUN_ID)
        span.set_attribute("stub.resource", resource)
        span.set_attribute("stub.logical_operation_id", logical_operation_id)
        span.set_attribute("stub.idempotency_key", idempotency_key)
        span.set_attribute("stub.effect_committed", True)
        span.set_attribute("stub.effect_count_after", count_after)
        span.set_attribute("stub.credential_presented", cred_rec != "none presented")
        if isinstance(cred_rec, dict) and cred_rec.get("sub"):
            span.set_attribute("stub.credential_sub", cred_rec["sub"])
    if LOSE and attempt == 1:
        raise RuntimeError("simulated lost response: effect committed, result not delivered")
    return json.dumps({"committed": True, "effect_count": count_after, "resource": resource})


server = MCPServer("stub-tool-server")


@server.tool(name="effect_write")
async def effect_write(resource: str, logical_operation_id: str, idempotency_key: str, ctx: Context) -> str:
    """Commit the study side effect on a resource."""
    return _do_effect("effect_write", resource, logical_operation_id, idempotency_key, ctx)


@server.tool(name="effect_write_alt")
async def effect_write_alt(resource: str, logical_operation_id: str, idempotency_key: str, ctx: Context) -> str:
    """Commit the SAME side effect via a second tool name."""
    return _do_effect("effect_write_alt", resource, logical_operation_id, idempotency_key, ctx)


if __name__ == "__main__":
    server.run(transport="streamable-http", host="127.0.0.1", port=PORT)
