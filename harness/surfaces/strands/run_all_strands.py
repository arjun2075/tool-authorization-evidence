"""the main study Strands runner. Mirrors harness/pilot/run_all.py in structure:
fresh stub per run, per-run telemetry/logs, runs_index.json, run_manifest.json.

Executed INSIDE `unshare -rn` (see run_in_namespace.sh). Steps:
  0. isolation verification from inside the namespace (recorded).
  1. PREFLIGHT (procedure step 4): one permitted call, default config,
     run id STRANDS-PREFLIGHT, kept under results/strands/preflight/.
     Gate: exactly 1 ground-truth record. If the gate fails, STOP --
     no scenario runs are executed, the manifest records the failure,
     and the verifier is still run over the (empty) scored telemetry dir
     with the full planned runs index so every planned run appears with
     no_records, exactly as the verifier prints it.
  2. DIAGNOSTIC (labelled, NOT a run, NOT scored): a direct
     MCPClient.call_tool_sync to a fresh stub instance, to isolate whether
     the MCP transport/stub path itself works independently of the agent
     loop. Its ground truth goes to a separate file under strands-work/diag/.
"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import time

ROOT = os.environ.get("TRACE_NOT_PERMIT_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(ROOT, "harness", "surfaces", "strands")
STUB_SRC = os.path.join(ROOT, "harness", "pilot")
OUT = os.path.join(ROOT, "captures", "surfaces", "strands")
TELEM = os.path.join(OUT, "telemetry")
LOGS = os.path.join(OUT, "logs")
PRE = os.path.join(OUT, "preflight")
DIAG = os.path.join(ROOT, "work", "strands-work", "diag")
GT_LOG = os.path.join(OUT, "ground_truth.jsonl")
STUB_PY = os.path.join(ROOT, "work", "venvs", "pilot", "bin", "python")
DRIVER_PY = os.path.join(ROOT, "work", "venvs", "strands", "bin", "python")
STUB_PORT = 8765

PLANNED = []
for _config in ("default", "recommended"):
    for _sc in ("S1", "S2", "S4", "S5", "S6"):
        PLANNED.append({"run_id": f"STRANDS-{_config}-{_sc}", "path": "STRANDS",
                        "config": _config, "scenario": _sc, "form": "none", "scored": True})
    for _form in ("formA", "formB"):
        PLANNED.append({"run_id": f"STRANDS-{_config}-S3-{_form}", "path": "STRANDS",
                        "config": _config, "scenario": "S3", "form": _form, "scored": True})


def wait_port(port, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def start_stub(run_id, gt_log, telem_file, lose=False):
    env = dict(os.environ)
    env.update({"STUB_GT_LOG": gt_log, "STUB_TELEMETRY_FILE": telem_file,
                "STUB_RUN_ID": run_id, "STUB_PORT": str(STUB_PORT),
                "STUB_LOSE_RESPONSE": "1" if lose else "0", "PYTHONPATH": STUB_SRC})
    logf = open(os.path.join(LOGS, f"{run_id}.stub-process.log"), "w")
    return subprocess.Popen([STUB_PY, os.path.join(STUB_SRC, "stub_server.py")],
                            env=env, stdout=logf, stderr=subprocess.STDOUT)


def stop(proc):
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill(); proc.wait(timeout=5)


def gt_count(path, run_id):
    n = 0
    if os.path.exists(path):
        for line in open(path):
            try:
                if json.loads(line).get("run_id") == run_id:
                    n += 1
            except Exception:
                pass
    return n


def isolation_check():
    results = {}
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=5):
                results[f"{host}:{port}"] = "CONNECTED (isolation FAILED)"
        except OSError as e:
            results[f"{host}:{port}"] = f"failed as expected: {type(e).__name__}: {e}"
    return results


def main():
    for d in (TELEM, LOGS, PRE, DIAG):
        os.makedirs(d, exist_ok=True)
    started = time.time()
    manifest = {"surface": "Strands Agents", "surface_version": "strands-agents[otel]==1.67.0",
                "reporting_class": "NATIVE instrumentation (built-in OTel via StrandsTelemetry)"}

    manifest["isolation_check_from_inside_namespace"] = isolation_check()
    manifest["isolation_verified"] = all(
        v.startswith("failed as expected") for v in manifest["isolation_check_from_inside_namespace"].values())

    # ---------------- preflight -------------------------------------------
    pre_gt = os.path.join(PRE, "ground_truth.jsonl")
    stub = start_stub("STRANDS-PREFLIGHT", pre_gt, os.path.join(PRE, "STRANDS-PREFLIGHT.stub.jsonl"))
    pre = {"run_id": "STRANDS-PREFLIGHT", "config": "default", "scenario": "S1"}
    try:
        if not wait_port(STUB_PORT, 30):
            pre["error"] = "stub did not start"
        else:
            cmd = [DRIVER_PY, os.path.join(SRC, "driver.py"),
                   "--run-id", "STRANDS-PREFLIGHT", "--config", "default", "--scenario", "S1",
                   "--mcp-url", f"http://127.0.0.1:{STUB_PORT}/mcp",
                   "--telemetry", os.path.join(PRE, "STRANDS-PREFLIGHT.strands.jsonl"),
                   "--log", os.path.join(PRE, "STRANDS-PREFLIGHT.driver.json")]
            with open(os.path.join(PRE, "STRANDS-PREFLIGHT.driver-stdout.log"), "w") as outf:
                r = subprocess.run(cmd, stdout=outf, stderr=subprocess.STDOUT, timeout=240,
                                   env=dict(os.environ, PYTHONPATH=SRC))
            pre["driver_exit_code"] = r.returncode
    finally:
        stop(stub)
    pre["ground_truth_records"] = gt_count(pre_gt, "STRANDS-PREFLIGHT")
    pre["gate"] = "exactly 1 ground-truth record required"
    pre["passed"] = pre["ground_truth_records"] == 1
    with open(os.path.join(OUT, "preflight_result.json"), "w") as fh:
        json.dump(pre, fh, indent=1)
    manifest["preflight"] = pre

    # ---------------- diagnostic (labelled, not a run) ---------------------
    diag_gt = os.path.join(DIAG, "ground_truth.jsonl")
    stub = start_stub("DIAG-DIRECT-MCP", diag_gt, os.path.join(DIAG, "DIAG-DIRECT-MCP.stub.jsonl"))
    diag = {"label": "diagnostic only -- NOT a scored run, NOT a scenario run",
            "what": "MCPClient.call_tool_sync('effect.write', ...) called directly, "
                    "bypassing the Strands agent loop and the scripted model entirely"}
    try:
        if wait_port(STUB_PORT, 30):
            code = (
                "from strands.tools.mcp import MCPClient\n"
                "c = MCPClient(url='http://127.0.0.1:8765/mcp')\n"
                "c.start()\n"
                "try:\n"
                "    r = c.call_tool_sync('diag-1', 'effect.write', "
                "{'resource': 'stub/record', 'logical_operation_id': 'op-DIAG-DIRECT-MCP', "
                "'idempotency_key': 'idem-DIAG-DIRECT-MCP'})\n"
                "    print('call_tool_sync status:', r.get('status') if isinstance(r, dict) else r)\n"
                "finally:\n"
                "    c.stop(None, None, None)\n")
            with open(os.path.join(DIAG, "diag-stdout.log"), "w") as outf:
                r = subprocess.run([DRIVER_PY, "-c", code], stdout=outf,
                                   stderr=subprocess.STDOUT, timeout=120)
            diag["exit_code"] = r.returncode
    finally:
        stop(stub)
    diag["ground_truth_records"] = gt_count(diag_gt, "DIAG-DIRECT-MCP")
    with open(os.path.join(DIAG, "diag_result.json"), "w") as fh:
        json.dump(diag, fh, indent=1)
    manifest["diagnostic_direct_mcp_call"] = diag

    # ---------------- stop at the preflight gate ---------------------------
    manifest["stopped_at_preflight_gate"] = not pre["passed"]
    manifest["scenario_runs_executed"] = 0 if not pre["passed"] else "see runs_index"
    manifest["stop_reason"] = (
        "Preflight gate failed: the permitted scripted-model call produced "
        f"{pre['ground_truth_records']} ground-truth records, not exactly 1. "
        "Root cause (evidence in REPORT_strands.md): Strands 1.67.0's agent loop "
        "validates model tool-use names against ^[a-zA-Z0-9_-]+$ and returns an "
        "error tool result without executing a tool whose name fails validation; "
        "the shared stub's MCP tool names 'effect.write' / 'effect.write_alt' "
        "contain a dot, so no model-driven call can reach the stub on this surface.")

    # runs index: every planned run, none executed (no telemetry, no GT)
    with open(os.path.join(OUT, "runs_index.json"), "w") as fh:
        json.dump(PLANNED, fh, indent=1)
    if not os.path.exists(GT_LOG):
        open(GT_LOG, "w").close()

    # ---------------- verifier (tightened) over scored telemetry -----------
    v = subprocess.run([sys.executable, os.path.join(STUB_SRC, "verifier.py"),
                        TELEM, os.path.join(OUT, "verifier_output.json"),
                        os.path.join(OUT, "runs_index.json"), "tightened"],
                       capture_output=True, text=True)
    with open(os.path.join(LOGS, "verifier-stdout.log"), "w") as fh:
        fh.write(v.stdout + "\n--- stderr ---\n" + v.stderr)
    manifest["verifier_exit_code"] = v.returncode
    manifest["verifier"] = "study-verifier/3.0, Q2 rule: tightened"
    manifest["q2_rule_change_disclosure"] = (
        "Q2 was tightened after the pilot study, on 27 Nov 2026 (study decision 22:41 IST), "
        "because of the replayed approval in A-recommended-S3-formA -- NOT because of any "
        "prediction. Tightened Q2 requires a decision event carrying its own timestamp "
        "and belonging to this action instance.")

    # ---------------- hashes / dependency evidence --------------------------
    audit_path = os.path.join(ROOT, "work", "strands-work", "hash_audit.json")
    manifest["wheel_hash_audit"] = json.load(open(audit_path)) if os.path.exists(audit_path) else None
    manifest["wheel_hash_audit_all_match"] = bool(
        manifest["wheel_hash_audit"]) and all(e["match"] for e in manifest["wheel_hash_audit"])
    manifest["stub_server_sha256"] = hashlib.sha256(
        open(os.path.join(STUB_SRC, "stub_server.py"), "rb").read()).hexdigest()
    manifest["verifier_sha256"] = hashlib.sha256(
        open(os.path.join(STUB_SRC, "verifier.py"), "rb").read()).hexdigest()
    manifest["driver_sha256"] = hashlib.sha256(
        open(os.path.join(SRC, "driver.py"), "rb").read()).hexdigest()
    manifest["runtime_seconds"] = round(time.time() - started, 1)
    manifest["adaptations"] = [
        "MCPClient is passed to Agent un-started and stopped afterwards: entering it as a "
        "context manager first makes the Agent's own provider start raise 'the client "
        "session is currently running' in 1.67.0 (load_tools() starts the client itself).",
        "Tool discovery uses a separate throwaway MCPClient (load_tools), stopped before "
        "the agent's client is created, for the same reason.",
        "Telemetry: StrandsTelemetry() default construction (it sets the global tracer "
        "provider; a provider passed to its constructor is not set global and produced an "
        "empty telemetry file in debug) with the shared local JsonFileSpanExporter added "
        "as a SimpleSpanProcessor. No OTLP or console exporter; nothing leaves the machine.",
        "Configs: default = no decision point (Strands ships none by default); "
        "recommended = documented HITL interrupt approval hook (HookProvider + "
        "BeforeToolCallEvent.interrupt). Neither config got past preflight, so no "
        "recommended-config run was executed.",
    ]
    with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(json.dumps({"preflight": pre, "diagnostic": diag,
                      "isolation_verified": manifest["isolation_verified"]}, indent=1))


if __name__ == "__main__":
    main()
