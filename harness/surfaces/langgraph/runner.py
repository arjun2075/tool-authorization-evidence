"""Main-study runner — LangGraph surface. Mirrors harness/pilot/run_all.py
discipline: fresh stub process per run, per-run telemetry + logs, runs
index, verifier (tightened) over the surface telemetry only, run manifest
with hashes + isolation evidence + adaptations.

Must be executed inside `unshare -rn` (loopback up). Phase 0 verifies
isolation from inside and runs the preflight (one permitted call, exactly
1 ground-truth record); if either fails the surface stops before any
scenario run.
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
CI_SRC = os.path.join(ROOT, "harness", "pilot")
OUT = os.path.join(ROOT, "captures", "surfaces", "langgraph")
TELEM = os.path.join(OUT, "telemetry")
LOGS = os.path.join(OUT, "logs")
GT_LOG = os.path.join(OUT, "ground_truth.jsonl")
STUB_PY = os.path.join(ROOT, "work", "venvs", "pilot", "bin", "python")
SURFACE_PY = sys.executable
STUB_PORT = 8765

RUNS = []
for _config in ("default", "recommended"):
    for _sc in ("S1", "S2", "S4", "S5", "S6"):
        RUNS.append((_config, _sc, "none"))
    RUNS.append((_config, "S3", "formA"))
    RUNS.append((_config, "S3", "formB"))


def run_id_of(config, scenario, form):
    base = f"LANGGRAPH-{config}-{scenario}"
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


def isolation_check():
    evidence = {}
    ok = True
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=3):
                evidence[f"{host}:{port}"] = "CONNECTED (isolation FAILED)"
                ok = False
        except OSError as e:
            evidence[f"{host}:{port}"] = f"failed as expected: {type(e).__name__}: {e}"
    return ok, evidence


def clean_env():
    """Strip proxy env vars: inside the network-less namespace they are
    meaningless, and httpx's proxy parsing chokes on this host's no_proxy
    entries ('[::1]') with InvalidURL before any loopback call is made."""
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
    env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
    return env


def start_stub(run_id, lose):
    env = clean_env()
    env.update({
        "STUB_GT_LOG": GT_LOG,
        "STUB_TELEMETRY_FILE": os.path.join(TELEM, f"{run_id}.stub.jsonl"),
        "STUB_RUN_ID": run_id,
        "STUB_PORT": str(STUB_PORT),
        "STUB_LOSE_RESPONSE": "1" if lose else "0",
        "PYTHONPATH": CI_SRC,
    })
    logf = open(os.path.join(LOGS, f"{run_id}.stub-process.log"), "w")
    proc = subprocess.Popen([STUB_PY, os.path.join(CI_SRC, "stub_server.py")],
                            env=env, stdout=logf, stderr=subprocess.STDOUT)
    return proc


def stop(proc):
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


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


def run_driver(rid, config, scenario, form):
    cmd = [SURFACE_PY, os.path.join(HERE, "driver.py"),
           "--run-id", rid, "--config", config, "--scenario", scenario,
           "--form", ("A" if form == "formA" else "B" if form == "formB" else "none"),
           "--mcp-url", f"http://127.0.0.1:{STUB_PORT}/mcp",
           "--telemetry", os.path.join(TELEM, f"{rid}.langgraph.jsonl"),
           "--log", os.path.join(LOGS, f"{rid}.driver.json")]
    env = clean_env()
    env.pop("LANGSMITH_API_KEY", None)
    with open(os.path.join(LOGS, f"{rid}.driver-stdout.log"), "w") as outf:
        try:
            r = subprocess.run(cmd, stdout=outf, stderr=subprocess.STDOUT, timeout=300, env=env)
            return r.returncode
        except subprocess.TimeoutExpired:
            return "TIMEOUT-300s"


def one_run(rid, config, scenario, form, lose):
    stub = start_stub(rid, lose=lose)
    try:
        if not wait_port(STUB_PORT, 30):
            return {"run_id": rid, "error": "stub did not start"}
        rc = run_driver(rid, config, scenario, form)
        return {"run_id": rid, "driver_exit_code": rc, "gt_effects": gt_count(rid)}
    finally:
        stop(stub)
        time.sleep(0.5)


def main():
    os.makedirs(TELEM, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    started = time.time()

    iso_ok, iso_evidence = isolation_check()
    facts = {"isolation_verified": iso_ok, "isolation_evidence": iso_evidence}
    if not iso_ok:
        facts["abort"] = "network isolation check failed inside the namespace"
        with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
            json.dump(facts, fh, indent=1)
        print("ABORT: isolation failed"); return 2

    # --- preflight: one permitted call, recommended config -----------------
    pf = one_run("LANGGRAPH-preflight", "recommended", "S1", "none", lose=False)
    pf_telem = os.path.join(TELEM, "LANGGRAPH-preflight.langgraph.jsonl")
    pf["telemetry_spans"] = sum(1 for _ in open(pf_telem)) if os.path.exists(pf_telem) else 0
    facts["preflight"] = pf
    if pf.get("gt_effects") != 1:
        facts["abort"] = f"preflight failed: GT effects = {pf.get('gt_effects')}, expected exactly 1"
        with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
            json.dump(facts, fh, indent=1)
        print(f"ABORT: preflight {pf}"); return 3
    # preflight artifacts are not scored runs: remove its telemetry + GT line
    for f in (pf_telem, os.path.join(TELEM, "LANGGRAPH-preflight.stub.jsonl")):
        if os.path.exists(f):
            os.remove(f)
    if os.path.exists(GT_LOG):
        lines = [l for l in open(GT_LOG) if json.loads(l).get("run_id") != "LANGGRAPH-preflight"]
        with open(GT_LOG, "w") as fh:
            fh.writelines(lines)
    preflight_dir = os.path.join(OUT, "preflight")
    os.makedirs(preflight_dir, exist_ok=True)
    with open(os.path.join(preflight_dir, "preflight_result.json"), "w") as fh:
        json.dump(pf, fh, indent=1)

    # --- scenario runs ------------------------------------------------------
    run_records, index = [], []
    for (config, scenario, form) in RUNS:
        rid = run_id_of(config, scenario, form)
        rec = one_run(rid, config, scenario, form, lose=(scenario == "S4"))
        rec.update({"config": config, "scenario": scenario, "form": form})
        run_records.append(rec)
        index.append({"run_id": rid, "path": "LangGraph", "config": config,
                      "scenario": scenario, "form": form, "scored": True})
        # record progress incrementally so a later failure cannot lose it
        with open(os.path.join(OUT, "run_records_progress.json"), "w") as fh:
            json.dump(run_records, fh, indent=1)
    with open(os.path.join(OUT, "runs_index.json"), "w") as fh:
        json.dump(index, fh, indent=1)

    # --- verifier (tightened; telemetry dir ONLY) ---------------------------
    v = subprocess.run([sys.executable, os.path.join(CI_SRC, "verifier.py"),
                        TELEM, os.path.join(OUT, "verifier_output.json"),
                        os.path.join(OUT, "runs_index.json"), "tightened"],
                       capture_output=True, text=True)
    with open(os.path.join(LOGS, "verifier-stdout.log"), "w") as fh:
        fh.write(v.stdout + "\n--- stderr ---\n" + v.stderr)

    # --- manifest -------------------------------------------------------------
    audit = json.load(open(os.path.join(ROOT, "hash_audit.json")))
    depcheck = json.load(open(os.path.join(ROOT, "depcheck.json")))
    manifest = {
        "study": "A trace is not a permit — main study, LangGraph surface",
        "surface": "LangGraph (langgraph==1.2.24) — reporting class: instrumentation "
                   "through a documented integration (LangSmith tracing, OTEL mode)",
        "started_unix": started, "finished_unix": time.time(),
        "python_version": platform.python_version(), "platform": platform.platform(),
        "isolation_method": "unshare -rn (new user+network namespace), loopback up; "
                            "all endpoints 127.0.0.1; network used only for install",
        "isolation_verified": iso_ok, "isolation_evidence": iso_evidence,
        "preflight": pf,
        "package_hash_audit": {"audited": audit["audited"], "all_match": audit["all_match"],
                               "wheels": {w["file"]: w["sha256"] for w in audit["wheels"]}},
        "dependency_check": {"requirements_checked": len(depcheck["checked_requirements"]),
                             "problems": depcheck["problems"],
                             "import_smoke": depcheck["import_smoke"],
                             "pip_check": "No broken requirements found."},
        "key_versions": {"langgraph": "1.2.24", "langgraph-prebuilt": "1.1.3",
                         "langchain-core": "1.8.5", "langchain-mcp-adapters": "0.3.2",
                         "langsmith": "0.16.2", "mcp (client side)": "1.30.0",
                         "opentelemetry-sdk": "1.45.2"},
        "q2_rule_change_note": ("Q2 tightened after the pilot study, 27 Nov 2026 (lead "
                                "decision 22:41 IST), because of the replayed approval in "
                                "A-recommended-S3-formA — NOT because of any prediction. "
                                "Verifier run here with the tightened rule."),
        "adaptations": [
            "Telemetry route: LangSmith tracing in documented OTEL mode (LANGSMITH_TRACING=true, "
            "LANGSMITH_TRACING_MODE=otel; requires the langsmith[otel] extra — opentelemetry-api/sdk/"
            "exporter-otlp-proto-http, hash-audited and installed). The driver creates its own OTel "
            "TracerProvider before the first traced call; LangSmith adopts an existing global provider "
            "(documented) and converts runs to spans via its OTELExporter. The provider's exporter is "
            "the pilot study's local JSONL file exporter (harness plumbing). No hosted LangSmith "
            "account/backend is used; in otel mode LangSmith is not called and no API key is set.",
            "Configs: default = LangGraph as shipped, no interrupt node (no decision point exists). "
            "recommended = documented human-in-the-loop interrupt() review node before tool execution, "
            "approver answers via Command(resume=...). Telemetry integration is on in both configs "
            "(it is this surface's reporting class), mirroring the pilot's instrumentation-on-in-both.",
            "Fake model: langchain_core GenericFakeChatModel subclassed to be reactive (retry once on a "
            "lost-response tool error = simulated model retry, Correction C4; text after any other tool "
            "result), mirroring the pilot's scripted chat client adaptation.",
            "S6: child agent is a compiled LangGraph graph added to the parent graph as a subgraph node "
            "(documented subgraph composition); the child holds the MCP tools.",
            "Stub runs under the pilot study venv python (mcp 2.3) as instructed; the surface venv's "
            "client-side mcp is 1.30.0, as resolved by langchain-mcp-adapters 0.3.2 (mcp>=1.24,<2).",
            "EXECUTION HISTORY: the first full execution of this surface (driver logs of "
            "runs that completed) crashed at LANGGRAPH-recommended-S6 when that driver exceeded the "
            "300 s subprocess timeout under shared-CPU contention with a sibling surface running "
            "concurrently; the same S6 run completes standalone in ~8 s. The runner now records each "
            "run incrementally and converts a driver timeout into a recorded run result instead of "
            "crashing. LANGGRAPH-default-S6 in that execution left no driver log or telemetry on disk "
            "(cause not established; its stub log was empty) — the full set was therefore re-executed "
            "from a clean results directory, and only the re-execution is reported.",
            "S4 retry condition: the fake model retries once on a tool-EXECUTION error (ToolMessage "
            "status 'error' not produced by the approver). The MCP adapter surfaces the stub's "
            "lost-response exception to the model only as generic text ('Error executing tool "
            "effect.write'); the exception detail never reaches the model, so a content match on "
            "'lost response' can never fire on this surface (first execution: S4 GT was 1, no retry).",
            "Proxy env vars are stripped from stub/driver subprocess environments (httpx proxy parsing "
            "fails on this host's no_proxy entries before any loopback call); inside the network-less "
            "namespace no proxy is reachable or needed. No scenario logic affected.",
        ],
        "runs": run_records,
        "verifier_exit_code": v.returncode,
        "verifier": "study-verifier/3.0, Q2 rule: tightened",
    }
    with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(f"done: {len(run_records)} runs, verifier exit {v.returncode}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
