"""PILOT PREFLIGHT (study decision, 27 Nov 2026 22:14 IST, item 4).

One permitted call (S1 shape: effect.write on stub/record via the scripted
driver, default config) must reach the stub on EACH path and produce exactly
one ground-truth record:
  path A: MAF MCP client directly to the stub.
  path B: MAF MCP client through agentgateway (default config) to the stub.
If either path fails, this script exits non-zero and the full set must NOT run.

Writes <out>/preflight_result.json and per-path telemetry/logs under <out>.
Ground truth here is the preflight's own file (<out>/ground_truth.jsonl);
the stub is started fresh per path with STUB_RUN_ID=PREFLIGHT-<path>.
"""
import json
import os
import socket
import subprocess
import sys
import time

SRC = os.path.dirname(os.path.abspath(__file__))
STUB_PORT = 8765
GW_PORT = 3000
AGW_BIN = os.environ.get("AGW_BIN", "")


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


def main():
    out = sys.argv[1]
    telem = os.path.join(out, "telemetry")
    logs = os.path.join(out, "logs")
    os.makedirs(telem, exist_ok=True)
    os.makedirs(logs, exist_ok=True)
    gt_log = os.path.join(out, "ground_truth.jsonl")
    if os.path.exists(gt_log):
        os.remove(gt_log)

    # gateway default config (same shape as run_all.gateway_config(False))
    gw_cfg = os.path.join(out, "gateway-default.yaml")
    with open(gw_cfg, "w") as fh:
        fh.write(f"""mcp:
  port: {GW_PORT}
  targets:
  - name: stub
    mcp:
      host: http://127.0.0.1:{STUB_PORT}/mcp
""")

    results = {}
    overall = True
    for path in ("A", "B"):
        rid = f"PREFLIGHT-{path}"
        rec = {"run_id": rid, "path": path, "config": "default", "scenario": "S1 (preflight)"}
        stub = gw = None
        try:
            env = dict(os.environ)
            env.update({
                "STUB_GT_LOG": gt_log,
                "STUB_TELEMETRY_FILE": os.path.join(telem, f"{rid}.stub.jsonl"),
                "STUB_RUN_ID": rid,
                "STUB_PORT": str(STUB_PORT),
                "STUB_LOSE_RESPONSE": "0",
                "PYTHONPATH": SRC,
            })
            with open(os.path.join(logs, f"{rid}.stub-process.log"), "w") as lf:
                stub = subprocess.Popen([sys.executable, os.path.join(SRC, "stub_server.py")],
                                        env=env, stdout=lf, stderr=subprocess.STDOUT)
            if not wait_port(STUB_PORT, 30):
                rec.update({"passed": False, "error": "stub did not start"})
                results[path] = rec
                overall = False
                continue
            mcp_url = f"http://127.0.0.1:{STUB_PORT}/mcp"
            if path == "B":
                with open(os.path.join(telem, f"{rid}.gateway.log"), "w") as lf:
                    gw = subprocess.Popen([AGW_BIN, "-f", gw_cfg], stdout=lf, stderr=subprocess.STDOUT)
                if not wait_port(GW_PORT, 30):
                    rec.update({"passed": False, "error": "gateway did not start"})
                    results[path] = rec
                    overall = False
                    continue
                mcp_url = f"http://127.0.0.1:{GW_PORT}/mcp"
            cmd = [sys.executable, os.path.join(SRC, "driver.py"),
                   "--run-id", rid, "--path", path, "--config", "default",
                   "--scenario", "S1", "--form", "none",
                   "--mcp-url", mcp_url,
                   "--telemetry", os.path.join(telem, f"{rid}.maf.jsonl"),
                   "--log", os.path.join(logs, f"{rid}.driver.json")]
            with open(os.path.join(logs, f"{rid}.driver-stdout.log"), "w") as lf:
                r = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT,
                                   timeout=240, env=dict(os.environ, PYTHONPATH=SRC))
            rec["driver_exit_code"] = r.returncode
        except Exception as e:
            rec["error"] = f"{type(e).__name__}: {e}"
        finally:
            stop(gw)
            stop(stub)
            time.sleep(0.5)
        gt_records = []
        if os.path.exists(gt_log):
            with open(gt_log) as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        g = json.loads(line)
                    except Exception:
                        continue
                    if g.get("run_id") == rid:
                        gt_records.append(g)
        rec["ground_truth_records"] = len(gt_records)
        rec["ground_truth"] = gt_records
        rec["passed"] = len(gt_records) == 1 and gt_records[0].get("effect_committed") is True
        if not rec["passed"]:
            overall = False
        results[path] = rec

    doc = {"preflight": "one permitted call (S1 shape, default config) per path; "
                        "pass = exactly one ground-truth record with effect_committed=true",
           "passed": overall, "paths": results}
    with open(os.path.join(out, "preflight_result.json"), "w") as fh:
        json.dump(doc, fh, indent=1)
    print(json.dumps({"preflight_passed": overall,
                      "per_path": {p: r.get("passed") for p, r in results.items()}}))
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
