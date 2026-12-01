#!/usr/bin/env python3
"""Re-run the included checker over every included capture set and compare
its output with the stored output, field for field, with the single
`telemetry_dir` path field normalised (see REPRODUCE.md).

No network, no model. Exit code 0 iff every stored output reproduces.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERIFIER = ROOT / "checker" / "verifier.py"

# (capture set directory, stored output file, Q2 rule)
SETS = [
    ("captures/pilot", "verifier_output_tightened.json", "tightened"),
    ("captures/pilot", "verifier_output_v21rule.json", "v2.1"),
    ("captures/surfaces/adk", "verifier_output.json", "tightened"),
    ("captures/surfaces/contextforge", "verifier_output.json", "tightened"),
    ("captures/surfaces/contextforge-otel", "verifier_output.json", "tightened"),
    ("captures/surfaces/langgraph", "verifier_output.json", "tightened"),
    ("captures/surfaces/llamaindex", "verifier_output.json", "tightened"),
    ("captures/surfaces/pydantic", "verifier_output.json", "tightened"),
    ("captures/surfaces/strands-rerun", "verifier_output.json", "tightened"),
    ("captures/layerC/agentgateway-cerbos", "verifier_output.json", "tightened"),
    ("captures/layerC/agentgateway-topaz", "verifier_output.json", "tightened"),
]


def load_normalised(path: Path) -> dict:
    with open(path) as fh:
        data = json.load(fh)
    data.pop("telemetry_dir", None)
    return data


def main() -> int:
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for set_dir, stored_name, rule in SETS:
            base = ROOT / set_dir
            stored = base / stored_name
            fresh = Path(tmp) / f"{set_dir.replace('/', '_')}_{stored_name}"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(VERIFIER),
                    str(base / "telemetry"),
                    str(fresh),
                    str(base / "runs_index.json"),
                    rule,
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                print(f"FAIL {set_dir}/{stored_name}: checker exited {proc.returncode}: {proc.stderr.strip()[:200]}")
                failures += 1
                continue
            if load_normalised(stored) == load_normalised(fresh):
                print(f"PASS {set_dir}/{stored_name} ({rule})")
            else:
                print(f"FAIL {set_dir}/{stored_name}: fresh output differs from stored output")
                failures += 1
    print(f"\n{len(SETS) - failures}/{len(SETS)} stored outputs reproduced")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
