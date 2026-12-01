"""E2E runner — patched Pydantic AI, approved + denied.

Starts the study's local OTLP receiver (collection infrastructure only),
runs e2e_driver.py twice (approved, denied) with the prep venv python,
then slices the receiver's combined JSONL into per-run telemetry files by
the e2e.run_id resource attribute — the study harness's run_all.py
pattern (harness/surfaces/pydantic/run_all.py in this repository).

Must be run inside the network-less namespace (unshare -rn, loopback up);
everything here talks to 127.0.0.1 only.
"""
import json
import os
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# Release edit (v1.1.0, following the v1.0.1 practice of dropping
# hard-coded working paths): the working tree's absolute path is
# replaced by the receiver's location in this repository, overridable
# through OTEL_RECEIVER_PATH. Same file, same port — no behaviour
# change.
RECEIVER = os.environ.get(
    "OTEL_RECEIVER_PATH",
    os.path.join(HERE, "..", "..", "harness", "surfaces", "pydantic",
                 "otlp_receiver.py"),
)
TELEM = os.path.join(HERE, "telemetry")
LOGS = os.path.join(HERE, "logs")
GT_FILE = os.path.join(HERE, "ground_truth.jsonl")
RECEIVER_OUT = os.path.join(LOGS, "otlp_receiver_all.jsonl")
OTLP_PORT = 4318
PY = sys.executable

RUNS = [
    ("approved", "PYDANTIC-PATCHED-E2E-APPROVED"),
    ("denied", "PYDANTIC-PATCHED-E2E-DENIED"),
]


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
    os.makedirs(TELEM, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    for f in (GT_FILE, RECEIVER_OUT):
        if os.path.exists(f):
            os.remove(f)

    recv_env = dict(os.environ, OTLP_RECEIVER_OUT=RECEIVER_OUT, OTLP_RECEIVER_PORT=str(OTLP_PORT))
    recv_log = open(os.path.join(LOGS, "otlp-receiver-process.log"), "w")
    receiver = subprocess.Popen([PY, RECEIVER], env=recv_env, stdout=recv_log, stderr=subprocess.STDOUT)
    records = []
    try:
        if not wait_port(OTLP_PORT, 30):
            print("FATAL: OTLP receiver did not start")
            return 1
        for case, rid in RUNS:
            env = dict(os.environ, E2E_GT_FILE=GT_FILE)
            with open(os.path.join(LOGS, f"{rid}.driver-stdout.log"), "w") as outf:
                r = subprocess.run(
                    [PY, os.path.join(HERE, "e2e_driver.py"), "--case", case,
                     "--run-id", rid, "--log", os.path.join(LOGS, f"{rid}.driver.json")],
                    stdout=outf, stderr=subprocess.STDOUT, timeout=240, env=env)
            gt = 0
            if os.path.exists(GT_FILE):
                gt = sum(1 for ln in open(GT_FILE) if json.loads(ln)["run_id"] == rid)
            records.append({"run_id": rid, "case": case, "driver_exit_code": r.returncode,
                            "ground_truth_tool_executions": gt})
            print(f"{rid}: exit={r.returncode} gt_executions={gt}")
    finally:
        stop(receiver)

    # slice receiver output per run (gate3.run_id pattern, here e2e.run_id)
    counts = {}
    per_run = {}
    if os.path.exists(RECEIVER_OUT):
        for line in open(RECEIVER_OUT):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            rid = (rec.get("resource") or {}).get("e2e.run_id")
            if rid:
                per_run.setdefault(rid, []).append(line)
    for rid, lines in per_run.items():
        with open(os.path.join(TELEM, f"{rid}.pydantic.jsonl"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        counts[rid] = len(lines)
    for rec in records:
        rec["spans_captured"] = counts.get(rec["run_id"], 0)

    index = [{"run_id": rid, "case": case, "path": "pydantic-ai-patched",
              "surface": "pydantic-ai patched (commit 4ee6a778)"} for case, rid in RUNS]
    with open(os.path.join(HERE, "runs_index.json"), "w") as fh:
        json.dump(index, fh, indent=1)
    with open(os.path.join(HERE, "run_summary.json"), "w") as fh:
        json.dump(records, fh, indent=1)
    print("summary:", json.dumps(records))
    return 0 if all(r["driver_exit_code"] == 0 for r in records) else 1


if __name__ == "__main__":
    sys.exit(main())
