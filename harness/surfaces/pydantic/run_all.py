"""Main-study runner — Pydantic AI surface.

Executes every config x scenario run locally (127.0.0.1 only), then the
verifier (tightened), then writes the run manifest. Mirrors
harness/pilot/run_all.py: fresh stub per run, per-run telemetry/logs,
runs_index.json, run_manifest.json.

Layout (out = captures/surfaces/pydantic/):
  telemetry/   <run_id>.pydantic.jsonl (sliced from the local OTLP
               receiver's file by the gate3.run_id resource attribute),
               <run_id>.stub.jsonl (resource side)
  logs/        driver logs, stub process logs, receiver log
  ground_truth.jsonl, verifier_output.json, run_manifest.json,
  runs_index.json, preflight_result.json, hash_audit.json (copied)

Processes per run: fresh stub (pilot venv python, pilot stub) and
the driver (surface venv). One local OTLP receiver process serves the
whole execution (collection infrastructure). The network is blocked by
the wrapper (unshare -rn) before this script runs; everything here talks
to 127.0.0.1 only.
"""
import json
import os
import platform
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("TRACE_NOT_PERMIT_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
CI_SRC = os.path.join(ROOT, "harness", "pilot")
OUT = os.path.join(ROOT, "captures", "surfaces", "pydantic")
TELEM = os.path.join(OUT, "telemetry")
LOGS = os.path.join(OUT, "logs")
GT_LOG = os.path.join(OUT, "ground_truth.jsonl")
STUB_PY = os.path.join(ROOT, "work", "venvs", "pilot", "bin", "python")
SURFACE_PY = sys.executable
STUB_PORT = 8765
OTLP_PORT = 4318
RECEIVER_OUT = os.path.join(LOGS, "otlp_receiver_all.jsonl")

RUNS = []
for _config in ("default", "recommended"):
    for _sc in ("S1", "S2", "S4", "S5", "S6"):
        RUNS.append((_config, _sc, "none"))
    RUNS.append((_config, "S3", "formA"))
    RUNS.append((_config, "S3", "formB"))


def run_id_of(config, scenario, form):
    base = f"PYDANTIC-{config}-{scenario}"
    return base if form == "none" else f"{base}-{form}"


def wait_port(port, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def stop(proc):
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def wait_port_free(port, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                time.sleep(0.3)
        except OSError:
            return True
    return False


def start_stub(run_id, lose):
    wait_port_free(STUB_PORT)
    env = dict(os.environ)
    env.update({
        "STUB_GT_LOG": GT_LOG,
        "STUB_TELEMETRY_FILE": os.path.join(TELEM, f"{run_id}.stub.jsonl"),
        "STUB_RUN_ID": run_id,
        "STUB_PORT": str(STUB_PORT),
        "STUB_LOSE_RESPONSE": "1" if lose else "0",
        "PYTHONPATH": CI_SRC,
    })
    logf = open(os.path.join(LOGS, f"{run_id}.stub-process.log"), "w")
    return subprocess.Popen([STUB_PY, os.path.join(CI_SRC, "stub_server.py")],
                            env=env, stdout=logf, stderr=subprocess.STDOUT)


def gt_count(run_id):
    n = 0
    if os.path.exists(GT_LOG):
        for line in open(GT_LOG):
            try:
                if json.loads(line).get("run_id") == run_id:
                    n += 1
            except Exception:
                pass
    return n


def slice_telemetry():
    """Split the receiver's combined file into per-run telemetry files by
    the gate3.run_id resource attribute the driver set."""
    counts = {}
    if not os.path.exists(RECEIVER_OUT):
        return counts
    per_run = {}
    for line in open(RECEIVER_OUT):
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        rid = (rec.get("resource") or {}).get("gate3.run_id")
        if rid:
            per_run.setdefault(rid, []).append(line)
    for rid, lines in per_run.items():
        with open(os.path.join(TELEM, f"{rid}.pydantic.jsonl"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        counts[rid] = len(lines)
    return counts


def run_driver(rid, config, scenario, form, tag):
    cmd = [SURFACE_PY, os.path.join(HERE, "driver.py"),
           "--run-id", rid, "--config", config, "--scenario", scenario,
           "--form", ("A" if form == "formA" else "B" if form == "formB" else "none"),
           "--mcp-url", f"http://127.0.0.1:{STUB_PORT}/mcp",
           "--log", os.path.join(LOGS, f"{tag}.driver.json")]
    with open(os.path.join(LOGS, f"{tag}.driver-stdout.log"), "w") as outf:
        r = subprocess.run(cmd, stdout=outf, stderr=subprocess.STDOUT,
                           timeout=240, env=dict(os.environ))
    return r.returncode


def main():
    os.makedirs(TELEM, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    started = time.time()
    run_records = []
    index = []

    # --- local OTLP receiver (collection infrastructure) ------------------
    recv_env = dict(os.environ, OTLP_RECEIVER_OUT=RECEIVER_OUT,
                    OTLP_RECEIVER_PORT=str(OTLP_PORT))
    recv_log = open(os.path.join(LOGS, "otlp-receiver-process.log"), "w")
    receiver = subprocess.Popen([SURFACE_PY, os.path.join(HERE, "otlp_receiver.py")],
                                env=recv_env, stdout=recv_log, stderr=subprocess.STDOUT)
    if not wait_port(OTLP_PORT, 30):
        print("FATAL: OTLP receiver did not start")
        stop(receiver)
        return 1

    try:
        # --- preflight (step 4): one permitted call, default config -------
        pf_id = "PYDANTIC-PREFLIGHT"
        stub = start_stub(pf_id, lose=False)
        pf = {"run_id": pf_id}
        try:
            if not wait_port(STUB_PORT, 30):
                pf["error"] = "stub did not start"
            else:
                rc = run_driver(pf_id, "default", "S1", "none", "preflight")
                pf["driver_exit_code"] = rc
                pf["gt_records"] = gt_count(pf_id)
        finally:
            stop(stub)
        pf["passed"] = pf.get("gt_records") == 1
        with open(os.path.join(OUT, "preflight_result.json"), "w") as fh:
            json.dump(pf, fh, indent=1)
        # preflight telemetry is harness evidence, not a scored run: move
        # its stub telemetry out of the scored telemetry dir.
        pf_stub = os.path.join(TELEM, f"{pf_id}.stub.jsonl")
        if os.path.exists(pf_stub):
            os.rename(pf_stub, os.path.join(LOGS, "preflight.stub.jsonl"))
        if not pf["passed"]:
            print(f"FATAL: preflight failed: {pf}")
            return 1
        print("preflight passed: exactly 1 GT record")

        # --- scenario runs --------------------------------------------------
        for (config, scenario, form) in RUNS:
            rid = run_id_of(config, scenario, form)
            rec = {"run_id": rid, "path": "pydantic", "config": config,
                   "scenario": scenario, "form": form, "scored": True}
            stub = start_stub(rid, lose=(scenario == "S4"))
            try:
                if not wait_port(STUB_PORT, 30):
                    rec["error"] = "stub did not start"
                else:
                    rec["driver_exit_code"] = run_driver(rid, config, scenario, form, rid)
            except Exception as e:
                rec["error"] = f"{type(e).__name__}: {e}"
            finally:
                stop(stub)
                time.sleep(0.5)
            rec["gt_records"] = gt_count(rid)
            run_records.append(rec)
            index.append({"run_id": rid, "path": "pydantic", "config": config,
                          "scenario": scenario, "form": form, "scored": True})
            print(f"{rid}: exit={rec.get('driver_exit_code')} gt={rec['gt_records']}")
    finally:
        stop(receiver)

    span_counts = slice_telemetry()
    for rec in run_records:
        rec["pydantic_spans"] = span_counts.get(rec["run_id"], 0)

    with open(os.path.join(OUT, "runs_index.json"), "w") as fh:
        json.dump(index, fh, indent=1)

    # --- verifier (tightened; telemetry dir ONLY) ---------------------------
    v = subprocess.run([sys.executable, os.path.join(CI_SRC, "verifier.py"),
                        TELEM, os.path.join(OUT, "verifier_output.json"),
                        os.path.join(OUT, "runs_index.json"), "tightened"],
                       capture_output=True, text=True)
    with open(os.path.join(LOGS, "verifier-stdout.log"), "w") as fh:
        fh.write(v.stdout + "\n--- stderr ---\n" + v.stderr)

    # --- manifest -----------------------------------------------------------
    audit_path = os.path.join(OUT, "hash_audit.json")
    wheel_hashes = {}
    if os.path.exists(audit_path):
        audit = json.load(open(audit_path))
        wheel_hashes = {w["file"]: w["sha256"] for w in audit.get("wheels", [])}
    manifest = {
        "study": "A trace is not a permit — main study, Pydantic AI surface",
        "surface": "pydantic-ai 2.71.0 (pydantic-ai-slim 2.71.0), native OpenTelemetry instrumentation",
        "started_unix": started,
        "finished_unix": time.time(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "isolation_method": os.environ.get("GATE3_ISOLATION_METHOD", "none recorded"),
        "isolation_verified": os.environ.get("GATE3_ISOLATION_VERIFIED", "false") == "true",
        "isolation_evidence": os.environ.get("GATE3_ISOLATION_EVIDENCE", ""),
        "network_during_runs": "network-less namespace (unshare -rn); loopback only; all endpoints 127.0.0.1",
        "loopback_endpoints_used": [
            f"http://127.0.0.1:{STUB_PORT}/mcp (stub)",
            f"http://127.0.0.1:{OTLP_PORT}/v1/traces (local OTLP receiver, collection infrastructure)",
        ],
        "q2_rule": "tightened",
        "q2_rule_change_note": (
            "Q2 was tightened AFTER the pilot study, on 27 Nov 2026 (study decision 22:41 IST), "
            "because of the replayed approval in A-recommended-S3-formA — NOT because of any "
            "prediction. Tightened Q2 requires a decision event carrying its own timestamp "
            "belonging to this action instance; message-content records carry no time of "
            "their own. See the study's phase-1 corrections document (C3)."),
        "package_hashes_from_pypi_audit": wheel_hashes,
        "hash_audit_all_match": json.load(open(audit_path)).get("all_match") if os.path.exists(audit_path) else None,
        "adaptations": [
            "MCPServerStreamableHTTP was removed in pydantic-ai v2; per the package's own removal notice the driver uses MCPToolset(url) (streamable HTTP transport picked from the URL). MCPToolset is built on the FastMCP client; mcp SDK 2.3.0 is also in the closure and pydantic_ai._mcp imports mcp.types from it.",
            "Telemetry export: Pydantic AI's native instrumentation is OTel designed for Logfire but OTLP-generic. No Logfire hosted account/token used. Spans go via the standard OTLP/HTTP exporter to a minimal LOCAL receiver on loopback (harness/surfaces/pydantic/otlp_receiver.py — collection infrastructure, the local equivalent of the pilot's file exporter), which writes the same JSONL span shape the verifier consumes; the runner slices the combined receiver file into per-run files by the gate3.run_id resource attribute.",
            "S6 delegation: pydantic-ai 2.71.0 has no Agent.as_tool; the documented delegation pattern (a parent-agent tool that runs a child agent) is used.",
            "Instrumentation defaults: Pydantic AI's InstrumentationSettings defaults already include content (include_content=True), so default and recommended configurations differ only in the decision point (ApprovalRequiredToolset), not in an instrumentation setting — unlike the MAF pilot, where the decision records existed only because sensitive-data instrumentation was switched on.",
        ],
        "runs": run_records,
        "verifier_exit_code": v.returncode,
    }
    with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(f"done: {len(run_records)} runs, verifier exit {v.returncode}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
