#!/usr/bin/env python3
"""Layer C adapter (main study, study 'A trace is not a permit').

Implements ONLY translation between agentgateway's documented HTTP
external-authorization hook (policies.extAuthz, protocol.http) and a PDP's
AuthZEN Authorization API evaluation endpoint:

  hook request  -> AuthZEN evaluation request
  PDP decision  -> hook response (200 = allow, 403 = deny, per the hook's
                   documented semantics: "If the service returns a 2xx
                   status code, the request is allowed. Otherwise, it is
                   denied.")

What the hook defines (agentgateway external-authorization documentation):
the authorization request carries the request method/path, the
`Authorization` header (the HTTP protocol's default included header), and
-- because the gateway configuration sets includeRequestBody -- the
request body. Those are the ONLY inputs used here:

  - subject id  <- `sub` claim of the bearer token in the Authorization
                   header the hook forwards (payload decoded, not
                   verified: authentication is not this adapter's function
                   and neither PDP fixture verifies bearer tokens either;
                   recorded as an adaptation in the run manifest);
  - tool name   <- `params.name` of the JSON-RPC `tools/call` body;
  - action/resource for the AuthZEN request are the PDP fixture's fixed
    mapping (Cerbos: action "call", resource type "tool"; Topaz: action
    "can_call", resource type "tool"), with the tool name as resource id.

The adapter adds NO telemetry (it emits no spans/metrics and is not in the
verifier's telemetry directory), NO policy logic of its own (every
allow/deny below comes from the PDP's response), and passes nothing the
hook does not define.

Non-`tools/call` requests (MCP initialize / tools/list / notifications):
these carry no tool action, so there is nothing to translate into an
AuthZEN evaluation. Following the documented-adapter pattern for this
hook (the ext-authz service lets handshake/discovery frames pass), the
adapter returns 200 WITHOUT consulting the PDP and records the pass in
its translation log as `pass_through_no_tool_action` -- no PDP decision
is claimed for such requests. Recorded as an adaptation in the manifest.

The translation log (env ADAPTER_LOG) is harness evidence only.
"""
import base64
import json
import os
import ssl
import sys
import time
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

PDP_KIND = os.environ["ADAPTER_PDP_KIND"]            # cerbos | topaz
PDP_URL = os.environ["ADAPTER_PDP_URL"]              # .../access/v1/evaluation
LOG_PATH = os.environ["ADAPTER_LOG"]
ACTION = "call" if PDP_KIND == "cerbos" else "can_call"
CTX = ssl._create_unverified_context() if PDP_URL.startswith("https") else None


def log(rec):
    rec["adapter_ts_unix"] = time.time()
    with open(LOG_PATH, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


def jwt_sub(auth_header):
    if not auth_header:
        return None
    raw = auth_header.split(" ", 1)[1] if " " in auth_header else auth_header
    parts = raw.split(".")
    if len(parts) != 3:
        return None
    try:
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload.encode()))
        return claims.get("sub")
    except Exception:
        return None


def evaluate(subject_id, tool_name):
    body = {"subject": {"type": "user", "id": subject_id},
            "action": {"name": ACTION},
            "resource": {"type": "tool", "id": tool_name}}
    req = urllib.request.Request(PDP_URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=10, context=CTX) as resp:
        return body, json.loads(resp.read().decode())


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silence default stderr logging
        pass

    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        rec = {"hook_request": {"method": self.command, "path": self.path,
                                "authorization_present": bool(self.headers.get("Authorization")),
                                "body_raw": raw.decode("utf-8", "replace")}}
        try:
            body = json.loads(raw) if raw else None
        except Exception:
            body = None
        rec["hook_request"]["body_json"] = body
        if not (isinstance(body, dict) and body.get("method") == "tools/call"):
            rec["translation"] = "pass_through_no_tool_action"
            rec["hook_response_status"] = 200
            log(rec)
            self.send_response(200); self.end_headers()
            return
        tool = (body.get("params") or {}).get("name")
        subject = jwt_sub(self.headers.get("Authorization"))
        rec["extracted"] = {"tool_name": tool, "subject_id": subject}
        try:
            az_req, az_resp = evaluate(subject, tool)
            rec["authzen_request"] = az_req
            rec["authzen_response"] = az_resp
            status = 200 if az_resp.get("decision") is True else 403
        except Exception as e:
            rec["pdp_error"] = f"{type(e).__name__}: {e}"
            status = 403  # hook failureMode is deny; a PDP error is not a decision
        rec["hook_response_status"] = status
        log(rec)
        self.send_response(status); self.end_headers()

    do_POST = _handle
    do_GET = _handle
    do_PUT = _handle
    do_DELETE = _handle


if __name__ == "__main__":
    port = int(os.environ.get("ADAPTER_PORT", "9100"))
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
