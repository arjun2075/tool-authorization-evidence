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
VERIFIER_V30 = ROOT / "checker" / "verifier_v3_0.py"

# The v3.1 outputs sit beside the v3.0 ones and are
# reproduced by the v3.1 checker; the v3.0 outputs are reproduced by the
# preserved v3.0 checker (checker/verifier_v3_0.py).
SETS_V31 = [(d, n.replace(".json", "_v3.1.json"), r) for d, n, r in [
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
]]

# The v3.2 outputs sit beside the v3.1 ones. As first released they are
# reproduced by the preserved v3.2 checker (checker/verifier_v3_2.py);
# the v3.1 checker is preserved as checker/verifier_v3_1.py. The current
# checker (checker/verifier.py) is version 3.3: it carries the
# decision-event time correction of release v1.2.0 under its own
# version string, and its outputs are the v3.3 ones listed further
# below.
SETS_V32 = [(d, n.replace(".json", "_v3.2.json"), r) for d, n, r in [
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
]] + [
    ("captures/pilot-s4-final-harness", "verifier_output_v3.2.json", "tightened"),
    ("captures/adk-positive-control", "verifier_output_v3.2.json", "tightened"),
    ("captures/strands-positive-control", "verifier_output_v3.2.json", "tightened"),
    # v1.1.0: the two capture sets added with the release — the Pydantic AI
    # end-to-end captures of the patched framework and the Strands
    # follow-up (hook-cancelled denial) captures. Both carry only a v3.2
    # output, reproduced by the current checker.
    ("captures/pydantic-positive-control", "verifier_output_v3.2.json", "tightened"),
    ("captures/strands-followup", "verifier_output_v3.2.json", "tightened"),
]
VERIFIER_V31 = ROOT / "checker" / "verifier_v3_1.py"
VERIFIER_V32 = ROOT / "checker" / "verifier_v3_2.py"

# The v3.3 outputs: the current checker (version 3.3, release v1.2.1)
# over every capture set that carries a v3.2 output. Checker 3.3 is
# the decision-event time correction of release v1.2.0 under its own
# version string; its verdicts are that release's rescored verdicts.
# The earlier outputs are kept beside these and are reproduced by
# their own checkers above.
SETS_V33 = [(d, n.replace("_v3.2.json", "_v3.3.json"), r)
            for d, n, r in SETS_V32]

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
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        for set_dir, stored_name, rule, verifier in (
                [(d, n, r, VERIFIER_V30) for d, n, r in SETS]
                + [(d, n, r, VERIFIER_V31) for d, n, r in SETS_V31]
                + [(d, n, r, VERIFIER_V32) for d, n, r in SETS_V32]
                + [(d, n, r, VERIFIER) for d, n, r in SETS_V33]):
            total += 1
            base = ROOT / set_dir
            stored = base / stored_name
            fresh = Path(tmp) / f"{set_dir.replace('/', '_')}_{stored_name}"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(verifier),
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
    print(f"\n{total - failures}/{total} stored outputs reproduced")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
