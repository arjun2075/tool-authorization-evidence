"""Post-hoc extraction of ContextForge's DB-stored telemetry, per run.

Why this exists: ContextForge 1.1.0 stores its execution telemetry in its
own database (tool_metrics in both configs; observability traces/spans,
permission_audit_log, security_events, token_usage_logs in the recommended
config). Its stdout log is near-silent during tool calls (shipped log level
ERROR), and the runner's live /observability API export returned no usable
payload during the runs. The gateway databases persist per config under
work/cf-otel-work/<config>/mcp.db, so the surface's own recorded telemetry is
extracted here, per run, bounded by the run's driver-log time window
(first/last driver event, +/-10 s). Rows are dumped VERBATIM as JSON objects
(one per line) into telemetry/<run_id>.contextforge.jsonl, with two disclosed
transforms only: (1) an added "_cf_table" key naming the source table;
(2) JSON-encoded string columns (attributes, roles_checked, context, ...)
are decoded into objects — the DB stores them as JSON text; decoding is
representation, not content change. No fields are renamed, added (beyond
_cf_table), removed, or re-typed otherwise.
"""
import json
import os
import sqlite3
from datetime import datetime, timezone

BASE = os.environ.get("TRACE_NOT_PERMIT_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUT = os.path.join(BASE, "captures", "surfaces", "contextforge-otel")
TELEM = os.path.join(OUT, "telemetry")
LOGS = os.path.join(OUT, "logs")
WORKROOT = os.path.join(BASE, "work", "cf-otel-work")

TABLES = {  # table -> timestamp column
    "tool_metrics": "timestamp",
    "observability_traces": "start_time",
    "observability_spans": "start_time",
    "permission_audit_log": "timestamp",
    "security_events": "timestamp",
    "token_usage_logs": "timestamp",
}
JSON_COLS = {"attributes", "resource_attributes", "roles_checked", "context",
             "threat_indicators", "input_schema", "output_schema"}


def decode_row(row):
    out = {}
    for k, v in dict(row).items():
        if k in JSON_COLS and isinstance(v, str):
            try:
                v = json.loads(v)
            except Exception:
                pass
        out[k] = v
    return out


def main():
    index = json.load(open(os.path.join(OUT, "runs_index.json")))
    summary = {}
    for entry in index:
        rid = entry["run_id"]
        config = entry["config"]
        dlog = json.load(open(os.path.join(LOGS, f"{rid}.driver.json")))
        times = [e["t"] for e in dlog.get("events", [])]
        if not times:
            summary[rid] = {"note": "no driver events; no window"}
            continue
        lo = datetime.fromtimestamp(min(times) - 10, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        hi = datetime.fromtimestamp(max(times) + 10, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        db = sqlite3.connect(os.path.join(WORKROOT, config, "mcp.db"))
        db.row_factory = sqlite3.Row
        counts = {}
        lines = []
        for table, tscol in TABLES.items():
            try:
                rows = db.execute(
                    f"SELECT * FROM {table} WHERE {tscol} >= ? AND {tscol} <= ? ORDER BY {tscol}",
                    (lo, hi)).fetchall()
            except Exception as e:
                counts[table] = f"ERR {e}"
                continue
            counts[table] = len(rows)
            for r in rows:
                rec = decode_row(r)
                rec["_cf_table"] = table
                lines.append(rec)
        with open(os.path.join(TELEM, f"{rid}.contextforge.jsonl"), "w") as fh:
            for rec in lines:
                fh.write(json.dumps(rec, default=str) + "\n")
        summary[rid] = {"window_utc": [lo, hi], "rows": counts, "total": len(lines)}
        db.close()
    with open(os.path.join(LOGS, "db_extraction_summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
