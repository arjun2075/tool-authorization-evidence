#!/usr/bin/env python3
"""Layer B minimal PEP harness (main study, study 'A trace is not a permit').

Stdlib-only HTTP client. Sends the requests listed in a job JSON file to a
PDP on loopback and records a verbatim transcript (request + response) as
JSONL. The harness contains NO policy logic: it forwards the fixture
AuthZEN requests and records whatever the PDP returns.

Telemetry: this harness emits no spans, no metrics and no logs of its own
beyond the transcript files it is explicitly asked to write. There is
therefore nothing to exclude by service.name; the harness has no
service.name and produces no telemetry stream.
"""
import base64
import json
import ssl
import sys
import urllib.request
import urllib.error


def main() -> int:
    job_path, out_path = sys.argv[1], sys.argv[2]
    with open(job_path) as f:
        job = json.load(f)
    ctx = ssl._create_unverified_context() if job.get("tls_insecure") else None
    records = []
    for step in job["steps"]:
        body = None
        headers = {"Content-Type": "application/json"}
        if step.get("body") is not None:
            body = json.dumps(step["body"]).encode()
        elif step.get("body_base64_of_file"):
            with open(step["body_base64_of_file"], "rb") as fh:
                body = json.dumps({"body": base64.b64encode(fh.read()).decode()}).encode()
        headers.update(step.get("headers", {}))
        req = urllib.request.Request(step["url"], data=body, headers=headers,
                                     method=step["method"])
        rec = {"name": step["name"], "method": step["method"], "url": step["url"],
               "request_body": json.loads(body) if body else None}
        try:
            with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
                raw = resp.read().decode("utf-8", "replace")
                rec["status"] = resp.status
                rec["response_headers"] = dict(resp.headers.items())
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            rec["status"] = e.code
            rec["response_headers"] = dict(e.headers.items()) if e.headers else {}
        except Exception as e:  # connection errors etc. are evidence too
            rec["status"] = None
            rec["error"] = f"{type(e).__name__}: {e}"
            raw = ""
        try:
            rec["response_body"] = json.loads(raw)
        except Exception:
            rec["response_body_raw"] = raw
        records.append(rec)
        print(f"{step['name']}: {rec.get('status')} {rec.get('error','')}")
    with open(out_path, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
