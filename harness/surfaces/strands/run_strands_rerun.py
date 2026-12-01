"""main-study closing step 2: Strands rerun with UNDERSCORE tool names.

Study decision (the main study decision, 28 Nov 2026): the the main study Strands stop was caused
by the stub's dotted tool names (effect.write) -- the study's own naming,
NOT a finding against the framework. Rename the tools with underscores and
run Strands; record the dotted-name behaviour as an observation only.

Executed INSIDE `unshare -rn`. Discipline mirrors the other surfaces:
  0. isolation verification from inside the namespace (recorded).
  1. import check of the reused, hash-audited Strands venv.
  2. PREFLIGHT: one permitted call (default config, S1 shape) must produce
     exactly 1 ground-truth record, else STOP -- no scenario runs.
  3. Full set: 14 runs (default + recommended x S1,S2,S4,S5,S6,S3-formA,
     S3-formB), fresh underscore stub per run (lost-response mode for S4).
  4. Corrected verifier (v3.0, tightened Q2) over the telemetry directory.

Outputs: captures/surfaces/strands-rerun/ (the original strands results tree
from the stopped attempt is left untouched).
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
SHARED_SRC = os.path.join(ROOT, "harness", "pilot")
OUT = os.path.join(ROOT, "captures", "surfaces", "strands-rerun")
TELEM = os.path.join(OUT, "telemetry")
LOGS = os.path.join(OUT, "logs")
PRE = os.path.join(OUT, "preflight")
GT_LOG = os.path.join(OUT, "ground_truth.jsonl")
STUB_PY = os.path.join(ROOT, "work", "venvs", "pilot", "bin", "python")
DRIVER_PY = os.path.join(ROOT, "work", "venvs", "strands", "bin", "python")
STUB_FILE = os.path.join(SRC, "stub_server_underscore.py")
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
                "STUB_LOSE_RESPONSE": "1" if lose else "0",
                "PYTHONPATH": SRC + os.pathsep + SHARED_SRC})
    logf = open(os.path.join(LOGS, f"{run_id}.stub-process.log"), "w")
    return subprocess.Popen([STUB_PY, STUB_FILE],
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


def run_driver(run_id, config, scenario, form, telem_dir, log_dir, gt_log):
    stub = start_stub(run_id, gt_log, os.path.join(telem_dir, f"{run_id}.stub.jsonl"),
                      lose=(scenario == "S4"))
    rec = {"run_id": run_id, "config": config, "scenario": scenario, "form": form}
    try:
        if not wait_port(STUB_PORT, 30):
            rec["error"] = "stub did not start"
        else:
            cmd = [DRIVER_PY, os.path.join(SRC, "driver.py"),
                   "--run-id", run_id, "--config", config, "--scenario", scenario,
                   "--form", {"formA": "A", "formB": "B"}.get(form, "none"),
                   "--mcp-url", f"http://127.0.0.1:{STUB_PORT}/mcp",
                   "--telemetry", os.path.join(telem_dir, f"{run_id}.strands.jsonl"),
                   "--log", os.path.join(log_dir, f"{run_id}.driver.json")]
            with open(os.path.join(log_dir, f"{run_id}.driver-stdout.log"), "w") as outf:
                r = subprocess.run(cmd, stdout=outf, stderr=subprocess.STDOUT, timeout=300,
                                   env=dict(os.environ, PYTHONPATH=SRC))
            rec["driver_exit_code"] = r.returncode
    finally:
        stop(stub)
    rec["ground_truth_records"] = gt_count(gt_log, run_id)
    return rec


def main():
    for d in (TELEM, LOGS, PRE):
        os.makedirs(d, exist_ok=True)
    started = time.time()
    manifest = {"surface": "Strands Agents",
                "surface_version": "strands-agents[otel]==1.67.0",
                "reporting_class": "NATIVE instrumentation (built-in OTel via StrandsTelemetry)",
                "run_kind": "main-study closing step 2 rerun with UNDERSCORE tool names "
                            "(stub variant: effect_write / effect_write_alt)",
                "observation_not_finding": (
                    "The main study's first attempt stopped at preflight because Strands 1.67.0's "
                    "agent loop rejects dotted MCP tool names. Per the author's the main study decision "
                    "(28 Nov 2026) that behaviour is an OBSERVATION about the study's own "
                    "tool naming, NOT a finding against the framework. This rerun uses "
                    "underscore names; all other surfaces' results stand on the dotted-name "
                    "stub. Tool naming is a stub property; verifier and ground-truth design "
                    "are unchanged.")}

    manifest["isolation_check_from_inside_namespace"] = isolation_check()
    manifest["isolation_verified"] = all(
        v.startswith("failed as expected") for v in manifest["isolation_check_from_inside_namespace"].values())

    # ---------------- import check (reused hash-audited venv) --------------
    imp = subprocess.run(
        [DRIVER_PY, "-c",
         "import strands, strands.tools.mcp, strands.telemetry, strands.hooks; "
         "import importlib.metadata as m; print(m.version('strands-agents'))"],
        capture_output=True, text=True, timeout=120)
    manifest["import_check"] = {"exit_code": imp.returncode,
                                "stdout": imp.stdout.strip(),
                                "stderr": imp.stderr.strip()[-500:]}
    if imp.returncode != 0:
        manifest["stopped_at_import_check"] = True
        with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
            json.dump(manifest, fh, indent=1)
        print(json.dumps({"stopped": "import check failed", "import_check": manifest["import_check"]}, indent=1))
        return

    # ---------------- preflight -------------------------------------------
    pre_gt = os.path.join(PRE, "ground_truth.jsonl")
    pre = run_driver("STRANDS-PREFLIGHT", "default", "S1", "none", PRE, PRE, pre_gt)
    pre["gate"] = "exactly 1 ground-truth record required"
    pre["passed"] = pre.get("ground_truth_records") == 1
    with open(os.path.join(OUT, "preflight_result.json"), "w") as fh:
        json.dump(pre, fh, indent=1)
    manifest["preflight"] = pre
    manifest["stopped_at_preflight_gate"] = not pre["passed"]

    records = []
    if pre["passed"]:
        for p in PLANNED:
            rec = run_driver(p["run_id"], p["config"], p["scenario"], p["form"],
                             TELEM, LOGS, GT_LOG)
            records.append(rec)
            # incremental progress so a later failure cannot lose earlier runs
            with open(os.path.join(OUT, "run_records_progress.json"), "w") as fh:
                json.dump(records, fh, indent=1)
    manifest["scenario_runs_executed"] = len(records)
    manifest["run_records"] = records

    with open(os.path.join(OUT, "runs_index.json"), "w") as fh:
        json.dump(PLANNED, fh, indent=1)
    if not os.path.exists(GT_LOG):
        open(GT_LOG, "w").close()

    # ---------------- verifier (corrected, tightened Q2) -------------------
    v = subprocess.run([sys.executable, os.path.join(SHARED_SRC, "verifier.py"),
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

    audit_path = os.path.join(ROOT, "work", "strands-work", "hash_audit.json")
    manifest["wheel_hash_audit"] = json.load(open(audit_path)) if os.path.exists(audit_path) else None
    manifest["wheel_hash_audit_all_match"] = bool(
        manifest["wheel_hash_audit"]) and all(e["match"] for e in manifest["wheel_hash_audit"])
    manifest["environment_reused"] = (
        "the main study's first-attempt environment (58 wheels hash-audited, "
        "all match); nothing reinstalled for this rerun.")
    for label, path in [("stub_server_underscore_sha256", STUB_FILE),
                        ("verifier_sha256", os.path.join(SHARED_SRC, "verifier.py")),
                        ("driver_sha256", os.path.join(SRC, "driver.py"))]:
        manifest[label] = hashlib.sha256(open(path, "rb").read()).hexdigest()
    manifest["runtime_seconds"] = round(time.time() - started, 1)
    manifest["adaptations"] = [
        "Stub variant with underscore tool names (effect_write / effect_write_alt) used "
        "ONLY for these Strands runs; identical to the shared stub in every other respect "
        "(diff verified: tool-name lines only, plus this variant's header note).",
        "Driver unchanged from the main study's first attempt: it discovers tool names from the "
        "MCP endpoint, so it picks up the underscore names without modification.",
        "MCPClient handling, StrandsTelemetry construction: as recorded in the first "
        "attempt's manifest adaptations (client passed un-started; telemetry via default "
        "StrandsTelemetry() construction plus local JsonFileSpanExporter).",
    ]
    with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(json.dumps({"preflight": pre, "runs": records,
                      "isolation_verified": manifest["isolation_verified"]}, indent=1))


if __name__ == "__main__":
    main()
