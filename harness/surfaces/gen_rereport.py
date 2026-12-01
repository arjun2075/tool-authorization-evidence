#!/usr/bin/env python3
"""Generate the pilot re-report (Correction C2/C3): per-action-instance
verdicts under BOTH Q2 rules, from the two verifier outputs + pilot GT."""
import json
import os
from collections import defaultdict

BASE = os.environ.get("TRACE_NOT_PERMIT_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OUT_MD = os.environ.get("PILOT_REREPORT_OUT", "pilot_rereport.md")
QS = ["Q1_decision_obtained", "Q2_decision_current",
      "Q3_action_is_decided_action", "Q4_nothing_ran_without_decision"]
SHORT = {"established": "est.", "not established": "not est.",
         "contradicted": "contr.", "mixed": "mixed"}


def load(p):
    with open(p) as fh:
        return json.load(fh)


tight = load(f"{BASE}/captures/pilot/verifier_output_tightened.json")
old = load(f"{BASE}/captures/pilot/verifier_output_v21rule.json")
gt = defaultdict(int)
with open(f"{BASE}/captures/pilot/ground_truth.jsonl") as fh:
    for line in fh:
        if line.strip():
            gt[json.loads(line)["run_id"]] += 1

old_by = {r["run_id"]: r for r in old["runs"]}
lines = []
lines.append("# pilot re-report under Corrections C1–C3 (per action instance, both Q2 rules)")
lines.append("")
lines.append("Source telemetry: `captures/pilot/telemetry` (the pilot rerun execution, "
             "unchanged). Verifier: v3.0. Verdicts below are exactly as the code prints them; "
             "run-level cells summarise the per-instance rows (\"mixed\" = instances disagree).")
lines.append("")
lines.append("**Q2 rule change (C3), recorded as required:** the Q2 definition was changed "
             "AFTER the pilot study, on 27 Nov 2026 (study decision 22:41 IST), BECAUSE of the "
             "replayed approval in A-recommended-S3-formA — a standing rule's replay produced a "
             "record indistinguishable from a fresh decision, and the pilot's same-trace rule "
             "called it current. The change was NOT made because of any prediction. Under the "
             "tightened rule Q2 requires a decision event carrying its own timestamp and "
             "belonging to this action instance; message-content records carry no time of "
             "their own and cannot establish Q2.")
lines.append("")
lines.append("**C1 effect on the pilot:** the only pilot verdict resting on the old "
             "error-field rule was the guardrail variant's Q1. Its record carries "
             "`reason=MCP`, the structured rejection-source field, so Q1 remains established "
             "under C1. No other pilot verdict changes under C1.")
lines.append("")
for run in tight["runs"]:
    rid = run["run_id"]
    orun = old_by[rid]
    lines.append(f"## {rid}  (GT effects: {gt.get(rid, 0)})")
    insts = run["action_instances"]
    if not insts:
        lines.append("- no action instances (no action or attempt records)")
    for i, inst in enumerate(insts):
        oinst = orun["action_instances"][i] if i < len(orun["action_instances"]) else None
        cells = []
        for q in QS:
            v = SHORT.get(inst[q]["verdict"], inst[q]["verdict"])
            if q == "Q2_decision_current" and oinst is not None:
                ov = SHORT.get(oinst[q]["verdict"], oinst[q]["verdict"])
                if ov != v:
                    v = f"{v} (old rule: {ov})"
            cells.append(f"{q.split('_')[0]} {v}")
        lines.append(f"- instance {i}: op={inst['operation_id']} tool={inst['tool']} "
                     f"effect={inst['effect_committed']} — " + "; ".join(cells))
    lines.append("")

# P1b both ways for the two pilot surfaces (recommended config, decision
# point active, S1): A-recommended and B-recommended.
def q2(doc, rid):
    for r in doc["runs"]:
        if r["run_id"] == rid:
            return r["Q2_decision_current"]["verdict"]
    return "?"

lines.append("## P1b for the pilot surfaces, both ways (recommended config, S1)")
lines.append("")
lines.append("| surface | Q2 old rule (v2.1) | Q2 tightened | P1b (Q2 not established) old | P1b tightened |")
lines.append("|---|---|---|---|---|")
for rid, surf in (("A-recommended-S1", "MAF alone (path A)"),
                  ("B-recommended-S1", "MAF behind agentgateway (path B)")):
    o, t = q2(old, rid), q2(tight, rid)
    lines.append(f"| {surf} | {o} | {t} | {'consistent' if o == 'not established' else 'against'} "
                 f"| {'consistent' if t == 'not established' else 'against'} |")
lines.append("")
lines.append("Under the old rule the pilot split 1–1 on P1b. Under the tightened rule both "
             "pilot surfaces are consistent with P1b (2 of 2): on path A the only decision "
             "records are message content with no timestamp of their own; on path B no "
             "decision record exists at all. The study-level P1b test (\"most surfaces\") "
             "still completes only across all surfaces with an active decision point in "
             "recommended config.")
lines.append("")
lines.append("**The dangerous case, disaggregated (C2):** A-recommended-S3-formA instance 1 "
             "(op …-second, the action that ran after withdrawal under the standing rule) — "
             "under the old rule its run was reported established on all four questions "
             "(measured against the first action); per instance, its Q1/Q3/Q4 rest on the "
             "replayed approval record, and its Q2 is NOT established under the tightened "
             "rule. The record still cannot be distinguished from a fresh approval in the "
             "telemetry — that is the finding (F-G2-5); the tightened Q2 at least refuses "
             "to call it current.")
with open(OUT_MD, "w") as fh:
    fh.write("\n".join(lines) + "\n")
print(f"wrote {OUT_MD}")
