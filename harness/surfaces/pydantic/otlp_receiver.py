"""Minimal LOCAL OTLP/HTTP trace receiver — collection infrastructure only.

Pydantic AI's native instrumentation is OpenTelemetry, designed for Logfire
but OTLP-generic. The main-study constraint is: telemetry to a LOCAL collector
only, no Logfire hosted account/token. This receiver is that local
collector: it accepts OTLP/HTTP protobuf trace exports on 127.0.0.1:4318
(POST /v1/traces), decodes them with the opentelemetry-proto packages, and
appends every span as one JSON line to the file named by env
OTLP_RECEIVER_OUT, in exactly the JSONL span shape the study's file exporter
(gate2-ci-repo/src/file_exporter.py) writes — trace_id/span_id hex, name,
start/end unix nano, status, attributes, events, resource, service_name —
so the verifier consumes it unchanged. It adds NO telemetry of its own and
makes no decision; it is the local equivalent of the pilot's file exporter,
moved across a loopback OTLP hop because Pydantic AI's documented
instrumentation configuration exports via OTLP (or a caller-supplied tracer
provider), and this receiver keeps the surface's own exporter configuration
(the standard OTLP exporter) in the loop.

Spans keep their resource attributes (including gate3.run_id, set by the
driver's tracer provider resource), which the runner uses to slice the
single receiver file into per-run telemetry files.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from google.protobuf.json_format import MessageToDict
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)

OUT = os.environ["OTLP_RECEIVER_OUT"]
_lock = threading.Lock()
_fh = open(OUT, "a", buffering=1)


def _scalar(v):
    """OTLP AnyValue dict (protobuf JSON form) -> plain scalar/list/dict."""
    if not isinstance(v, dict):
        return v
    if "stringValue" in v:
        return v["stringValue"]
    if "boolValue" in v:
        return v["boolValue"]
    if "intValue" in v:
        return int(v["intValue"])
    if "doubleValue" in v:
        return v["doubleValue"]
    if "arrayValue" in v:
        return [_scalar(x) for x in v["arrayValue"].get("values", [])]
    if "kvlistValue" in v:
        return {kv["key"]: _scalar(kv.get("value", {})) for kv in v["kvlistValue"].get("values", [])}
    return v


def _attrs(attr_list):
    return {a["key"]: _scalar(a.get("value", {})) for a in attr_list or []}


def handle_export(body):
    req = ExportTraceServiceRequest()
    req.ParseFromString(body)
    doc = MessageToDict(req)
    lines = []
    for rs in doc.get("resourceSpans", []):
        resource = _attrs(rs.get("resource", {}).get("attributes"))
        for ss in rs.get("scopeSpans", []):
            for sp in ss.get("spans", []):
                status = sp.get("status", {}) or {}
                rec = {
                    "trace_id": sp.get("traceId"),
                    "span_id": sp.get("spanId"),
                    "parent_span_id": sp.get("parentSpanId"),
                    "name": sp.get("name"),
                    "start_time_unix_nano": int(sp["startTimeUnixNano"]) if sp.get("startTimeUnixNano") else None,
                    "end_time_unix_nano": int(sp["endTimeUnixNano"]) if sp.get("endTimeUnixNano") else None,
                    "status": status.get("code"),
                    "status_description": status.get("message"),
                    "attributes": _attrs(sp.get("attributes")),
                    "events": [
                        {
                            "name": ev.get("name"),
                            "timestamp": int(ev["timeUnixNano"]) if ev.get("timeUnixNano") else None,
                            "attributes": _attrs(ev.get("attributes")),
                        }
                        for ev in sp.get("events", []) or []
                    ],
                    "resource": resource,
                    "service_name": resource.get("service.name"),
                }
                lines.append(json.dumps(rec, default=str))
    if lines:
        with _lock:
            for ln in lines:
                _fh.write(ln + "\n")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path.rstrip("/") == "/v1/traces":
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            try:
                handle_export(body)
                self.send_response(200)
                self.send_header("Content-Type", "application/x-protobuf")
                self.end_headers()
                self.wfile.write(b"")
            except Exception as e:  # surface the failure to the exporter
                self.send_response(500)
                self.end_headers()
                self.wfile.write(str(e).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):  # keep stdout clean
        pass


if __name__ == "__main__":
    port = int(os.environ.get("OTLP_RECEIVER_PORT", "4318"))
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
