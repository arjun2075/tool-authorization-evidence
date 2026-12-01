"""Supplementary: rerun ONLY the two Strands S6 runs after the delegate-args
harness fix ({"input": ...} for Agent.as_tool). Attempt-1 S6 artifacts are
preserved under results/strands-rerun/logs/s6-attempt1/. Re-runs the verifier
over the full telemetry dir and updates run_manifest.json."""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_strands_rerun as R

recs = []
for cfg in ("default", "recommended"):
    recs.append(R.run_driver(f"STRANDS-{cfg}-S6", cfg, "S6", "none", R.TELEM, R.LOGS, R.GT_LOG))
print(json.dumps(recs, indent=1))

# verifier over the full telemetry dir
v = subprocess.run([sys.executable, os.path.join(R.SHARED_SRC, "verifier.py"),
                    R.TELEM, os.path.join(R.OUT, "verifier_output.json"),
                    os.path.join(R.OUT, "runs_index.json"), "tightened"],
                   capture_output=True, text=True)
with open(os.path.join(R.LOGS, "verifier-stdout.log"), "w") as fh:
    fh.write(v.stdout + "\n--- stderr ---\n" + v.stderr)

mpath = os.path.join(R.OUT, "run_manifest.json")
m = json.load(open(mpath))
for rec in recs:
    for i, old in enumerate(m["run_records"]):
        if old["run_id"] == rec["run_id"]:
            m["run_records"][i] = rec
m["verifier_exit_code"] = v.returncode
m["adaptations"].append(
    "S6 attempt 1 (both configs) produced 0 effects: the scripted parent model passed "
    "{\"prompt\": ...} to the Agent.as_tool delegate tool, whose generated schema takes "
    "the prompt under \"input\"; the child failed with 'Input prompt is blank' before any "
    "tool call. Harness bug, fixed in driver.py; S6 rerun as attempt 2, attempt-1 "
    "artifacts preserved under logs/s6-attempt1/. No other run is affected (the delegate "
    "argument is used only by S6).")
with open(mpath, "w") as fh:
    json.dump(m, fh, indent=1)
print("verifier exit:", v.returncode)
