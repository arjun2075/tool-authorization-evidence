"""Local file span exporter: one JSON object per span per line.

Used by every in-process component (MAF driver, stub) so all telemetry lands in
plain JSONL files under out/telemetry/. Nothing is exported anywhere else.
"""
import json
import threading

from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult


def span_to_dict(span):
    ctx = span.get_span_context()
    parent = span.parent
    res = {}
    try:
        res = dict(span.resource.attributes) if span.resource else {}
    except Exception:
        res = {}
    events = []
    for ev in span.events or []:
        events.append({
            "name": ev.name,
            "timestamp": ev.timestamp,
            "attributes": dict(ev.attributes or {}),
        })
    return {
        "trace_id": format(ctx.trace_id, "032x"),
        "span_id": format(ctx.span_id, "016x"),
        "parent_span_id": format(parent.span_id, "016x") if parent else None,
        "name": span.name,
        "start_time_unix_nano": span.start_time,
        "end_time_unix_nano": span.end_time,
        "status": str(span.status.status_code) if span.status else None,
        "status_description": span.status.description if span.status else None,
        "attributes": dict(span.attributes or {}),
        "events": events,
        "resource": res,
        "service_name": res.get("service.name"),
    }


class JsonFileSpanExporter(SpanExporter):
    def __init__(self, path):
        self._path = path
        self._lock = threading.Lock()
        self._fh = open(path, "a", buffering=1)  # line buffered

    def export(self, spans):
        try:
            with self._lock:
                for s in spans:
                    self._fh.write(json.dumps(span_to_dict(s), default=str) + "\n")
            return SpanExportResult.SUCCESS
        except Exception:
            return SpanExportResult.FAILURE

    def shutdown(self):
        try:
            self._fh.close()
        except Exception:
            pass

    def force_flush(self, timeout_millis=30000):
        return True
