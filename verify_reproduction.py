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
# the v3.1 checker is preserved as checker/verifier_v3_1.py. The v3.3
# checker (release v1.2.1) is preserved as checker/verifier_v3_3.py and
# reproduces the v3.3 outputs listed further below. The current checker
# (checker/verifier.py) is version 3.6; the preserved 3.4 and 3.5
# checkers sit beside it as checker/verifier_v3_4.py and
# checker/verifier_v3_5.py. The v3.6 checker is preserved as
# checker/verifier_v3_6.py; the current checker (checker/verifier.py)
# is version 3.7.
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
VERIFIER_V33 = ROOT / "checker" / "verifier_v3_3.py"
VERIFIER_V34 = ROOT / "checker" / "verifier_v3_4.py"
VERIFIER_V35 = ROOT / "checker" / "verifier_v3_5.py"
VERIFIER_V36 = ROOT / "checker" / "verifier_v3_6.py"

# The v3.3 outputs: checker 3.3 (release v1.2.1) over every capture set
# that carries a v3.2 output. Checker 3.3 is the decision-event time
# correction of release v1.2.0 under its own version string; its
# verdicts are that release's rescored verdicts. The earlier outputs
# are kept beside these and are reproduced by their own checkers above.
SETS_V33 = [(d, n.replace("_v3.2.json", "_v3.3.json"), r)
            for d, n, r in SETS_V32]

# The v3.4, v3.5 and v3.6 outputs (release v1.3.0): every capture set
# above rescored under the tightened rule by each later checker. The
# pilot set is covered under the tightened rule only; its v2.1-rule
# outputs end at v3.3. Each generation's outputs are reproduced by that
# generation's checker.
_BASE_V34 = [
    ("captures/pilot", "verifier_output_tightened_v3.4.json", "tightened"),
] + [(d, n.replace("_v3.2.json", "_v3.4.json"), r)
     for d, n, r in SETS_V32
     if d != "captures/pilot"]
SETS_V34 = _BASE_V34
SETS_V35 = [(d, n.replace("_v3.4.json", "_v3.5.json"), r)
            for d, n, r in SETS_V34]
SETS_V36 = [(d, n.replace("_v3.4.json", "_v3.6.json"), r)
            for d, n, r in SETS_V34]

# The matched-run arms (release v1.3.0): each arm's capture directory
# carries the outputs recorded with the run and the rescored outputs
# beside them. Each output is reproduced by the checker named in its
# entry. The three first-generation Strands arms also carry their first
# run's captures (captures-step1/) with that generation's outputs.
ARM_SETS = [
    # (capture directory, [(stored output, checker), ...])
    ("arms/pydantic-unpatched/captures/surfaces/pydantic",
     [("verifier_output.json", VERIFIER_V33),
      ("verifier_output_rescore33.json", VERIFIER_V33),
      ("verifier_output_v3.4.json", VERIFIER_V34),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/pydantic-patched/captures/surfaces/pydantic",
     [("verifier_output.json", VERIFIER_V33),
      ("verifier_output_rescore33.json", VERIFIER_V33),
      ("verifier_output_v3.4.json", VERIFIER_V34),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/pydantic-unpatched-s4/captures/surfaces/pydantic",
     [("verifier_output.json", VERIFIER_V35),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/pydantic-patched-s4/captures/surfaces/pydantic",
     [("verifier_output.json", VERIFIER_V35),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/strands-unpatched/captures/surfaces/strands-rerun",
     [("verifier_output.json", VERIFIER_V34),
      ("verifier_output_v3.3.json", VERIFIER_V33),
      ("verifier_output_v3.4.json", VERIFIER_V34),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/strands-unpatched/captures-step1/surfaces/strands-rerun",
     [("verifier_output.json", VERIFIER_V33),
      ("verifier_output_rescore33.json", VERIFIER_V33),
      ("verifier_output_v3.4.json", VERIFIER_V34)]),
    ("arms/strands-pr/captures/surfaces/strands-rerun",
     [("verifier_output.json", VERIFIER_V35),
      ("verifier_output_v3.3.json", VERIFIER_V33),
      ("verifier_output_v3.4.json", VERIFIER_V34),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/strands-pr/captures-step1/surfaces/strands-rerun",
     [("verifier_output.json", VERIFIER_V33),
      ("verifier_output_rescore33.json", VERIFIER_V33),
      ("verifier_output_v3.4.json", VERIFIER_V34)]),
    ("arms/strands-pr-followup/captures/surfaces/strands-rerun",
     [("verifier_output.json", VERIFIER_V34),
      ("verifier_output_v3.3.json", VERIFIER_V33),
      ("verifier_output_v3.4.json", VERIFIER_V34),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/strands-pr-followup/captures-step1/surfaces/strands-rerun",
     [("verifier_output.json", VERIFIER_V33),
      ("verifier_output_rescore33.json", VERIFIER_V33),
      ("verifier_output_v3.4.json", VERIFIER_V34)]),
    ("arms/strands-pr-timing/captures/surfaces/strands-rerun",
     [("verifier_output.json", VERIFIER_V35),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/strands-unpatched-s4/captures/surfaces/strands-rerun",
     [("verifier_output.json", VERIFIER_V35),
      ("verifier_output_v3.5.json", VERIFIER_V35),
      ("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/strands-pr-s4/captures/surfaces/strands-rerun",
     [("verifier_output_v3.6.json", VERIFIER_V36)]),
    ("arms/strands-pr-followup-s4/captures/surfaces/strands-rerun",
     [("verifier_output_v3.6.json", VERIFIER_V36)]),
]

# The negative controls (release v1.3.0): the 3.5 and 3.6 outputs over
# controls/telemetry are covered here. The 3.3 and 3.4 outputs and the
# diagnostic variant output were scored when only some of the controls
# existed; the runs index now enumerates all seven, so those three are
# stored for the record and are not covered (see REPRODUCE.md).
CONTROL_SETS = [
    ("controls", "verifier_output_v3.5.json", "tightened", VERIFIER_V35),
    ("controls", "verifier_output_v3.6.json", "tightened", VERIFIER_V36),
]

# The v3.7 rescoring of the baseline surface (release v1.4.0): the
# Pydantic AI 2.71.0 main-study captures rescored with checker 3.7.
# No verdict changes against v3.6; the differences are the verifier
# string, the product outcome field map and the fields-compared lists.
SETS_V37 = [
    ("captures/surfaces/pydantic", "verifier_output_v3.7.json", "tightened"),
]

# The shipped-event arms (release v1.4.0): the merged-commit arm and
# the release 2.81.0 arm, each scored with checker 3.7 (the current
# checker). Both stored outputs of each arm are covered.
NEW_ARM_SETS = [
    ("arms/pydantic-merged/captures/surfaces/pydantic",
     [("verifier_output.json", VERIFIER),
      ("verifier_output_v3.7.json", VERIFIER)]),
    ("arms/pydantic-release/captures/surfaces/pydantic",
     [("verifier_output.json", VERIFIER),
      ("verifier_output_v3.7.json", VERIFIER)]),
]

# The mutation fixture (release v1.4.0): the merged-commit capture set
# with the retry attempt's approval event removed, scored with
# checker 3.7. Both stored outputs are covered.
MUTATION_SETS = [
    ("captures/pydantic-merged-mutation", "verifier_output.json", "tightened", VERIFIER),
    ("captures/pydantic-merged-mutation", "verifier_output_v3.7.json", "tightened", VERIFIER),
]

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
        entries = (
                [(d, n, r, VERIFIER_V30) for d, n, r in SETS]
                + [(d, n, r, VERIFIER_V31) for d, n, r in SETS_V31]
                + [(d, n, r, VERIFIER_V32) for d, n, r in SETS_V32]
                + [(d, n, r, VERIFIER_V33) for d, n, r in SETS_V33]
                + [(d, n, r, VERIFIER_V34) for d, n, r in SETS_V34]
                + [(d, n, r, VERIFIER_V35) for d, n, r in SETS_V35]
                + [(d, n, r, VERIFIER_V36) for d, n, r in SETS_V36]
                + [(d, n, "tightened", v) for d, files in ARM_SETS
                   for n, v in files]
                + [(d, n, r, VERIFIER) for d, n, r in SETS_V37]
                + [(d, n, "tightened", v) for d, files in NEW_ARM_SETS
                   for n, v in files]
                + MUTATION_SETS
                + CONTROL_SETS)
        for set_dir, stored_name, rule, verifier in entries:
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
