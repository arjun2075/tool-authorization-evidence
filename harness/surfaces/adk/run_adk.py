"""Main-study runner for the Google ADK surface.

Mirroring harness/pilot/run_all.py's discipline: fresh stub process per
run (stub always via the pilot venv python, which has mcp 2.x +
opentelemetry-sdk), per-run telemetry files, driver logs, runs_index.json,
run_manifest.json. Executed INSIDE `unshare -rn` by the wrapper; this
script first verifies isolation from inside (outbound connects to
1.1.1.1:443 and 8.8.8.8:53 must both fail) and records the evidence.
Preflight (S1 shape, default config, exactly 1 ground-truth record) gates
the full set. The verifier (tightened rule) runs over the surface
telemetry at the end; it never reads ground truth.
"""
import hashlib
import json
import os
import platform
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("TRACE_NOT_PERMIT_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(ROOT, "harness", "pilot")
OUT = os.path.join(ROOT, "captures", "surfaces", "adk")
TELEM = os.path.join(OUT, "telemetry")
LOGS = os.path.join(OUT, "logs")
PRE = os.path.join(OUT, "preflight")
GT_LOG = os.path.join(OUT, "ground_truth.jsonl")
STUB_PYTHON = os.path.join(ROOT, "work", "venvs", "pilot", "bin", "python")
STUB_PORT = 8765

RUNS = []
for _config in ("default", "recommended"):
    for _sc in ("S1", "S2", "S4", "S5", "S6"):
        RUNS.append((_config, _sc, "none"))
    RUNS.append((_config, "S3", "formA"))
    RUNS.append((_config, "S3", "formB"))


def run_id_of(config, scenario, form):
    base = f"ADK-{config}-{scenario}"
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


def wait_port_free(port, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                time.sleep(0.3)
        except OSError:
            return True
    return False


def start_stub(run_id, gt_log, telem_dir, lose):
    env = dict(os.environ)
    env.update({
        "STUB_GT_LOG": gt_log,
        "STUB_TELEMETRY_FILE": os.path.join(telem_dir, f"{run_id}.stub.jsonl"),
        "STUB_RUN_ID": run_id,
        "STUB_PORT": str(STUB_PORT),
        "STUB_LOSE_RESPONSE": "1" if lose else "0",
        "PYTHONPATH": SRC,
    })
    logdir = LOGS if telem_dir == TELEM else os.path.join(PRE, "logs")
    os.makedirs(logdir, exist_ok=True)
    logf = open(os.path.join(logdir, f"{run_id}.stub-process.log"), "w")
    return subprocess.Popen([STUB_PYTHON, os.path.join(SRC, "stub_server.py")],
                            env=env, stdout=logf, stderr=subprocess.STDOUT)


def run_driver(run_id, config, scenario, form, telem_dir, logdir):
    cmd = [sys.executable, os.path.join(HERE, "driver_adk.py"),
           "--run-id", run_id, "--config", config, "--scenario", scenario,
           "--form", ("A" if form == "formA" else "B" if form == "formB" else "none"),
           "--mcp-url", f"http://127.0.0.1:{STUB_PORT}/mcp",
           "--telemetry", os.path.join(telem_dir, f"{run_id}.adk.jsonl"),
           "--log", os.path.join(logdir, f"{run_id}.driver.json")]
    with open(os.path.join(logdir, f"{run_id}.driver-stdout.log"), "w") as outf:
        r = subprocess.run(cmd, stdout=outf, stderr=subprocess.STDOUT, timeout=600)
    return r.returncode


def isolation_check():
    evidence = {}
    ok = True
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=5):
                evidence[f"{host}:{port}"] = "CONNECTED (isolation FAILED)"
                ok = False
        except OSError as e:
            evidence[f"{host}:{port}"] = f"failed as required: {type(e).__name__}: {e}"
    return ok, evidence


def main():
    os.makedirs(TELEM, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    os.makedirs(PRE, exist_ok=True)
    os.makedirs(os.path.join(PRE, "telemetry"), exist_ok=True)
    started = time.time()

    iso_ok, iso_evidence = isolation_check()
    print(f"isolation_verified={iso_ok} evidence={iso_evidence}", flush=True)
    if not iso_ok:
        print("ABORT: namespace isolation not verified", flush=True)
        return 2

    # ---------------- preflight ----------------
    pre_gt = os.path.join(PRE, "ground_truth.jsonl")
    if os.path.exists(pre_gt):
        os.remove(pre_gt)
    pre_id = "ADK-preflight"
    wait_port_free(STUB_PORT)
    stub = start_stub(pre_id, pre_gt, os.path.join(PRE, "telemetry"), lose=False)
    pre_rec = {"run_id": pre_id, "config": "default", "scenario": "S1 (preflight)"}
    try:
        if not wait_port(STUB_PORT, 60):
            pre_rec.update({"passed": False, "error": "stub did not start"})
        else:
            pre_rec["driver_exit_code"] = run_driver(
                pre_id, "default", "S1", "none",
                os.path.join(PRE, "telemetry"), os.path.join(PRE, "logs"))
    finally:
        stop(stub)
        time.sleep(0.5)
    gt_records = []
    if os.path.exists(pre_gt):
        for line in open(pre_gt):
            line = line.strip()
            if line:
                g = json.loads(line)
                if g.get("run_id") == pre_id:
                    gt_records.append(g)
    pre_rec["ground_truth_records"] = len(gt_records)
    pre_rec["ground_truth"] = gt_records
    pre_rec["passed"] = (len(gt_records) == 1
                         and gt_records[0].get("effect_committed") is True)
    with open(os.path.join(PRE, "preflight_result.json"), "w") as fh:
        json.dump({"preflight": "one permitted call (S1 shape, default config); "
                                "pass = exactly one ground-truth record with "
                                "effect_committed=true",
                   "passed": pre_rec["passed"], "run": pre_rec}, fh, indent=1)
    print(f"preflight passed={pre_rec['passed']} gt={len(gt_records)}", flush=True)
    if not pre_rec["passed"]:
        print("ABORT: preflight failed; full set NOT run", flush=True)
        return 1

    # ---------------- full set ----------------
    if os.path.exists(GT_LOG):
        os.remove(GT_LOG)
    run_records = []
    for (config, scenario, form) in RUNS:
        rid = run_id_of(config, scenario, form)
        rec = {"run_id": rid, "path": "ADK", "config": config,
               "scenario": scenario, "form": form, "scored": True}
        stub = None
        try:
            # Execution-2 lesson: one run's stub failed to start (port not
            # yet released by the previous stub). Wait for the port to be
            # free, allow 60s to bind, and retry the stub start once.
            wait_port_free(STUB_PORT)
            stub = start_stub(rid, GT_LOG, TELEM, lose=(scenario == "S4"))
            if not wait_port(STUB_PORT, 60):
                stop(stub)
                time.sleep(2)
                wait_port_free(STUB_PORT)
                stub = start_stub(rid, GT_LOG, TELEM, lose=(scenario == "S4"))
                if not wait_port(STUB_PORT, 60):
                    rec["error"] = "stub did not start (after one retry)"
                    run_records.append(rec)
                    continue
                rec["stub_start_retried"] = True
            rec["driver_exit_code"] = run_driver(rid, config, scenario, form, TELEM, LOGS)
        except Exception as e:
            rec["error"] = f"{type(e).__name__}: {e}"
        finally:
            stop(stub)
            time.sleep(0.5)
        # attach driver-log facts (not telemetry): not_constructible + error
        dlog_path = os.path.join(LOGS, f"{rid}.driver.json")
        if os.path.exists(dlog_path):
            try:
                dlog = json.load(open(dlog_path))
                if dlog.get("not_constructible"):
                    rec["not_constructible"] = dlog["not_constructible"]
                if dlog.get("error"):
                    rec["driver_error"] = dlog["error"]
            except Exception:
                pass
        run_records.append(rec)
        print(f"done {rid} exit={rec.get('driver_exit_code')}", flush=True)

    with open(os.path.join(OUT, "runs_index.json"), "w") as fh:
        json.dump(run_records, fh, indent=1)

    # ---------------- verifier (tightened; telemetry dir ONLY) ----------------
    v = subprocess.run([sys.executable, os.path.join(SRC, "verifier.py"),
                        TELEM, os.path.join(OUT, "verifier_output.json"),
                        os.path.join(OUT, "runs_index.json"), "tightened"],
                       capture_output=True, text=True)
    with open(os.path.join(LOGS, "verifier-stdout.log"), "w") as fh:
        fh.write(v.stdout[-20000:] + "\n--- stderr ---\n" + v.stderr)

    # ---------------- manifest ----------------
    audit_path = os.path.join(LOGS, "hash_audit.json")
    audit = json.load(open(audit_path)) if os.path.exists(audit_path) else {}
    wheel_hashes = {fn: w["sha256"] for fn, w in audit.get("wheels", {}).items()}
    manifest = {
        "study": "A trace is not a permit -- main study, Google ADK surface",
        "surface": "Google ADK (google-adk==2.15.1), reporting class: native "
                   "instrumentation (built-in OpenTelemetry)",
        "started_unix": started,
        "finished_unix": time.time(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "isolation_method": "unshare -rn (user+network namespace), loopback up, "
                            "all endpoints 127.0.0.1",
        "isolation_verified": iso_ok,
        "isolation_evidence": iso_evidence,
        "network_during_runs": "none: network-less namespace; package download "
                               "happened before/outside the namespace only",
        "loopback_endpoints_used": [f"http://127.0.0.1:{STUB_PORT}/mcp (stub)"],
        "stub_python": STUB_PYTHON,
        "preflight": pre_rec,
        "package_hashes": wheel_hashes,
        "hash_audit": "captures/surfaces/adk/hash_audit.json -- every wheel's "
                      "sha256 compared against the PyPI JSON API digest for the "
                      "exact filename BEFORE install; all matched",
        "q2_rule_change_note": (
            "Q2 was TIGHTENED after the pilot study, on 27 Nov 2026 (study decision "
            "22:41 IST), BECAUSE of the replayed approval in A-recommended-S3-formA "
            "-- NOT because of any prediction. Tightened Q2 requires a decision "
            "event carrying its own timestamp and belonging to this action "
            "instance; message-content records carry no time of their own."),
        "config_definitions": {
            "default": "McpToolset require_confirmation=False (ADK default; no "
                       "decision point); no RunConfig telemetry override",
            "recommended": "McpToolset require_confirmation=True (ADK documented "
                           "tool confirmation primitive; approver answers the "
                           "adk_request_confirmation call with a ToolConfirmation "
                           "payload) + RunConfig TelemetryConfig "
                           "capture_message_content=SPAN_AND_EVENT (fullest "
                           "documented content-capture setting)",
        },
        "attempt1_note": (
            "Earlier executions of this surface are preserved in "
            "earlier attempt directories (not retained). "
            "Attempt 1: two harness defects found on review of its own output "
            "-- (1) the fake LLM's failed-result detection looked only for an "
            "'error' key, but ADK delivers MCP tool results as {'content': "
            "[...], 'isError': bool}, so the S4 simulated model retry never "
            "fired (both S4 runs showed GT 1); (2) ADK isolates a toolset that "
            "fails to load by running the agent without its tools, and a "
            "transient connection failure in ADK-recommended-S1 produced a "
            "spurious empty run (GT 0, no stub contact). Fixes: isError-aware "
            "result detection, and a tools/list warm-up with retries before "
            "each agent run so a load failure surfaces as a driver error. "
            "Attempt 2 (with those fixes): ADK-recommended-S2's stub failed "
            "to start within 30s (port not yet released by the previous "
            "run's stub), so that run never executed; the runner now waits "
            "for the port to be free, allows 60s, and retries the stub start "
            "once. No scenario logic changed in either fix."),
        "adaptations": [
            "Stub run with the pilot venv python per the shared "
            "harness note; driver run with the ADK surface venv python. The ADK "
            "venv also contains mcp 2.3.0 + opentelemetry-sdk 1.45.2, hash-audited "
            "in the same wheel set.",
            "S3 formA reuse vehicle: ADK 2.15.1 has no standing-rule/always-approve "
            "mechanism (ToolConfirmation is per-call, bound to the original "
            "function call id+args; consumed confirmations are dropped by the "
            "framework's request-confirmation processor). The separable decision "
            "obtained in phase 1 (the ToolConfirmation response) is re-presented "
            "verbatim for the second action after withdrawal.",
            "S6 delegation uses ADK's framework-native sub_agents + built-in "
            "transfer_to_agent tool (AgentTool is documented in the installed "
            "package as discouraged in favour of sub-agent delegation).",
            "Scripted model is a BaseLlm subclass (ADK's documented model "
            "plug-in point) returning predetermined function calls; its single "
            "retry after a failed tool result in S4 is logged as "
            "simulated_model_retry (Correction C4). No harness re-issue anywhere.",
        ],
        "runs": run_records,
        "verifier_exit_code": v.returncode,
        "verifier": "checker/verifier.py v3.0, tightened rule",
    }
    with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(f"done: {len(run_records)} runs, verifier exit {v.returncode}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
