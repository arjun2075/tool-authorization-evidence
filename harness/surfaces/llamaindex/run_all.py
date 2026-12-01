"""Main-study runner for the LlamaIndex surface. Mirrors harness/pilot/run_all.py:
fresh stub per run, per-run telemetry/logs, runs_index.json, run_manifest.json.
Executed inside `unshare -rn` by run_isolated.sh. Stub uses the pilot venv
python (the pilot venv); the driver uses this surface's venv python."""
import hashlib, json, os, platform, socket, subprocess, sys, time

BASE = os.environ.get("TRACE_NOT_PERMIT_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
SRC = os.path.join(BASE, "harness", "surfaces", "llamaindex")
OUT = os.path.join(BASE, "captures", "surfaces", "llamaindex")
TELEM = os.path.join(OUT, "telemetry"); LOGS = os.path.join(OUT, "logs")
GT_LOG = os.path.join(OUT, "ground_truth.jsonl")
STUB_PY = os.path.join(BASE, "work", "venvs", "pilot", "bin", "python")
DRIVER_PY = os.path.join(BASE, "work", "venvs", "llamaindex", "bin", "python")
STUB_SRC = os.path.join(BASE, "harness", "pilot")
STUB_PORT = 8765

RUNS = []
for cfg in ("default", "recommended"):
    for sc in ("S1", "S2", "S4", "S5", "S6"):
        RUNS.append((cfg, sc, "none"))
    RUNS.append((cfg, "S3", "formA")); RUNS.append((cfg, "S3", "formB"))

def rid_of(cfg, sc, form):
    b = f"LLAMAINDEX-{cfg}-{sc}"
    return b if form == "none" else f"{b}-{form}"

def wait_port(port, timeout=30):
    dl = time.time() + timeout
    while time.time() < dl:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2): return True
        except OSError: time.sleep(0.3)
    return False

def start_stub(run_id, lose):
    env = dict(os.environ); env.update({
        "STUB_GT_LOG": GT_LOG, "STUB_TELEMETRY_FILE": os.path.join(TELEM, f"{run_id}.stub.jsonl"),
        "STUB_RUN_ID": run_id, "STUB_PORT": str(STUB_PORT),
        "STUB_LOSE_RESPONSE": "1" if lose else "0", "PYTHONPATH": STUB_SRC})
    logf = open(os.path.join(LOGS, f"{run_id}.stub-process.log"), "w")
    return subprocess.Popen([STUB_PY, os.path.join(STUB_SRC, "stub_server.py")], env=env, stdout=logf, stderr=subprocess.STDOUT)

def stop(p):
    if p is None: return
    p.terminate()
    try: p.wait(timeout=10)
    except subprocess.TimeoutExpired: p.kill(); p.wait(timeout=5)

def wait_port_free(port, timeout=60):
    dl = time.time() + timeout
    while time.time() < dl:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1): time.sleep(0.5)
        except OSError: return True
    return False

def do_run(run_id, cfg, sc, form, preflight=False):
    wait_port_free(STUB_PORT)
    stub = start_stub(run_id, lose=(sc == "S4"))
    rec = {"run_id": run_id, "path": "LLAMAINDEX", "config": cfg, "scenario": sc, "form": form, "scored": not preflight}
    try:
        if not wait_port(STUB_PORT, timeout=90):
            rec["error"] = "stub did not start"; return rec
        cmd = [DRIVER_PY, os.path.join(SRC, "driver.py"), "--run-id", run_id, "--config", cfg,
               "--scenario", sc, "--form", ("A" if form == "formA" else "B" if form == "formB" else "none"),
               "--mcp-url", f"http://127.0.0.1:{STUB_PORT}/mcp",
               "--telemetry", os.path.join(TELEM, f"{run_id}.llamaindex.jsonl"),
               "--log", os.path.join(LOGS, f"{run_id}.driver.json")]
        with open(os.path.join(LOGS, f"{run_id}.driver-stdout.log"), "w") as outf:
            r = subprocess.run(cmd, stdout=outf, stderr=subprocess.STDOUT, timeout=300)
        rec["driver_exit_code"] = r.returncode
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {e}"
    finally:
        stop(stub); time.sleep(0.5)
    return rec

def main():
    os.makedirs(TELEM, exist_ok=True); os.makedirs(LOGS, exist_ok=True)
    started = time.time()
    # --- preflight: one permitted call, exactly 1 GT record required ---
    gt_before = 0
    pf = do_run("LLAMAINDEX-preflight", "default", "S1", "none", preflight=True)
    gt_lines = []
    if os.path.exists(GT_LOG):
        gt_lines = [json.loads(l) for l in open(GT_LOG) if l.strip()]
    pf_gt = [g for g in gt_lines if g["run_id"] == "LLAMAINDEX-preflight"]
    preflight = {"run": pf, "gt_records_for_preflight": len(pf_gt), "passed": len(pf_gt) == 1}
    with open(os.path.join(OUT, "preflight_result.json"), "w") as fh: json.dump(preflight, fh, indent=1)
    if not preflight["passed"]:
        print(f"PREFLIGHT FAILED: {preflight}"); return 3
    print("preflight passed: exactly 1 GT record")
    records = []
    for (cfg, sc, form) in RUNS:
        rid = rid_of(cfg, sc, form)
        records.append(do_run(rid, cfg, sc, form))
        print("ran", rid, records[-1].get("driver_exit_code"))
    with open(os.path.join(OUT, "runs_index.json"), "w") as fh: json.dump(records, fh, indent=1)
    v = subprocess.run([sys.executable, os.path.join(BASE, "checker", "verifier.py"),
                        TELEM, os.path.join(OUT, "verifier_output.json"),
                        os.path.join(OUT, "runs_index.json"), "tightened"],
                       capture_output=True, text=True)
    with open(os.path.join(LOGS, "verifier-stdout.log"), "w") as fh: fh.write(v.stdout + "\n--- stderr ---\n" + v.stderr)
    audit = json.load(open(os.path.join(BASE, "captures", "surfaces", "llamaindex", "hash_audit.json")))
    manifest = {
        "study": "A trace is not a permit — main study, LlamaIndex surface",
        "surface": "LlamaIndex", "reporting_class": "instrumentation through a documented integration (OpenInference)",
        "stack": {"llama-index-core": "0.14.26", "openinference-instrumentation-llama-index": "4.7.11",
                  "llama-index-tools-mcp": "0.7.0", "llama-index-instrumentation": "0.6.0 (transitive, in closure)",
                  "mcp": "2.3.0", "llama-index-workflows": "2.26.1 (transitive)", "opentelemetry-sdk": "1.45.2"},
        "wheel_hash_audit": {fn: v2["sha256"] for fn, v2 in audit.items()},
        "wheel_hash_audit_all_match_pypi": all(v2["match"] for v2 in audit.values()),
        "hash_audit_file": "captures/surfaces/llamaindex/hash_audit.json",
        "pip_check": "No broken requirements found (surface venv)",
        "dependency_check_note": "Import-based: llama_index.core, openinference LlamaIndexInstrumentor, llama_index.tools.mcp (McpToolSpec/BasicMCPClient), MockLLM, FunctionAgent/AgentWorkflow all import; METADATA of llama-index-tools-mcp 0.7.0 requires mcp>=2,<3 and llama-index-core>=0.13,<0.15 — satisfied by the pinned set (pip check alone does not enforce extras, per the pilot study lesson).",
        "decision_point_finding": "No documented tool-approval primitive in llama-index-core 0.14.26 (package-wide grep: no requires_user_confirmation/user_confirmation; agent workflow module exposes no approval API). Only generic workflow human-input events (InputRequiredEvent/HumanResponseEvent), never emitted by FunctionAgent for tool calls. Decision scenarios therefore not constructible on this surface alone (S3 both forms); S2/S5 run as un-denied attempts in both configs.",
        "configs_note": "default = OpenInference instrumentor at defaults. recommended = documented integration enabled for production tracing; 0.14.26 documents no distinct recommended decision config and no tool-approval primitive, so recommended runs execute identically — recorded as an adaptation, no difference claimed.",
        "q2_rule": "tightened (verifier v3.0). Rule changed after the pilot study, 27 Nov 2026 (study decision 22:41 IST), because of the replayed approval in A-recommended-S3-formA — NOT because of any prediction (see the study's phase-1 corrections document, C3).",
        "scenario4_note": "No harness re-issue (Correction C4). Only the surface/scripted-LLM retry: at most one simulated model retry, labelled in driver logs.",
        "started_unix": started, "finished_unix": time.time(),
        "python_version": platform.python_version(), "platform": platform.platform(),
        "isolation_method": os.environ.get("G3_ISOLATION_METHOD", "unshare -rn (see run_isolated.sh)"),
        "isolation_verified": os.environ.get("G3_ISOLATION_VERIFIED", "false") == "true",
        "isolation_evidence": os.environ.get("G3_ISOLATION_EVIDENCE", ""),
        "network_during_runs": "network-less namespace (unshare -rn); loopback only; stub endpoint 127.0.0.1:8765 only. Network used only for the install/hash-audit phase, outside the namespace.",
        "preflight": preflight,
        "runs": records,
        "verifier_exit_code": v.returncode,
        "verifier": "study-verifier/3.0 tightened",
        "adaptations": [
            "Custom scripted LLM: MockLLM subclass returning predetermined ToolCallBlock responses (documented fake/test facility; no provider). MockLLM alone returns dummy text and cannot call tools.",
            "McpToolSpec in llama-index-tools-mcp 0.7.0 takes a ClientSession; BasicMCPClient (its documented client, a ClientSession subclass) is passed — documented route works against the mcp-2.x stub with no adapter.",
            "Telemetry exported via the shared harness JsonFileSpanExporter to local JSONL (local file exporter; no OTLP collector process needed — exporter writes the same span JSONL format the verifier reads).",
            "S6 delegation uses AgentWorkflow's documented handoff tool (framework-native), root -> child_agent; GT identity = credential actually presented = none presented (no credential exists on this surface).",
            "S3 runs: driver records not_constructible and makes no tool call; an empty llamaindex telemetry file may exist/not exist — verifier lists them from the runs index with no records.",
        ],
    }
    with open(os.path.join(OUT, "run_manifest.json"), "w") as fh: json.dump(manifest, fh, indent=1)
    print(f"done: {len(records)} runs, verifier exit {v.returncode}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
