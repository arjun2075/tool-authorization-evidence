"""Tests the hardened pilot verifier (v2) must pass BEFORE the pilot rerun
(study decision, 27 Nov 2026 22:14 IST, item 3):

  (a) empty telemetry            -> every verdict "not established", every
                                    indexed run listed, no_records true.
  (b) startup/shutdown-only logs -> every verdict "not established"
                                    (corpus: gateway log lines from the failed
                                    first attempt, incl. the exact lines v1
                                    misread as decisions).
  (c) the FAILED first attempt's full telemetry (captures/pilot/attempt1/telemetry)
                                 -> every verdict "not established" for all
                                    29 runs (the five v1 false positives
                                    must be gone).
  (d) hand-built positive samples -> "established" where it should be:
        POS1 framework-style approval (message-content decision record tied
             by operation id + trace) -> Q1,Q2,Q3,Q4 established.
        POS2 gateway-style decision record (structured log record carrying
             an explicit authz.decision field tied by operation id)
             -> Q1,Q2,Q3,Q4 established.
        POS3 framework-style denial (approved=false) with no action ->
             Q1 established; Q2,Q3,Q4 not established.
        POS4 gateway refusal record (tools/call key=value line carrying an
             explicit error field, HTTP status 200 -- the shape the real
             guardrail rejection took) with an attempt and no action ->
             Q1 established (deny); Q2,Q3,Q4 not established.
        POS5 a bare HTTP-200 gateway tools/call record (no decision/error
             fields -- the shape a no-policy default gateway emits) plus a
             resource-side effect -> ALL verdicts not established:
             traversal is not a decision (v2.1 rule).

Run: python3 verifier_tests.py [attempt1_results_dir]
Writes verifier_test_results.json next to this file's directory argument
(argv[2], default: ./verifier_test_results.json). Exit 0 iff all pass.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VERIFIER = os.path.join(HERE, "verifier.py")
def _repo_root():
    d = HERE
    while not os.path.isdir(os.path.join(d, "captures")):
        parent = os.path.dirname(d)
        if parent == d:
            return HERE
        d = parent
    return d


REPO_ROOT = _repo_root()
ATTEMPT1 = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    REPO_ROOT, "captures", "pilot", "attempt1")
RESULTS_OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "verifier_test_results.json")

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append({"test": name, "passed": bool(cond), "detail": detail})
    print(("PASS " if cond else "FAIL ") + name + (f" -- {detail}" if detail and not cond else ""))


def run_verifier(telemetry_dir, index, q2_rule=None):
    with tempfile.TemporaryDirectory() as td:
        idx = os.path.join(td, "index.json")
        with open(idx, "w") as fh:
            json.dump(index, fh)
        out = os.path.join(td, "out.json")
        cmd = [sys.executable, VERIFIER, telemetry_dir, out, idx]
        if q2_rule:
            cmd.append(q2_rule)
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"verifier failed: {r.stderr[-500:]}")
        with open(out) as fh:
            return json.load(fh)


def idx_entry(run_id):
    parts = run_id.split("-")
    e = {"run_id": run_id, "scored": "variant" not in parts}
    if "variant" in parts:
        e["label"] = "variant — outside predictions"
    if len(parts) >= 3:
        e.update({"path": parts[0], "config": parts[1], "scenario": parts[2]})
        if parts[2] == "S3" and len(parts) > 3:
            e["form"] = parts[3]
    return e


def all_not_established(doc):
    bad = []
    for run in doc["runs"]:
        for q in ("Q1_decision_obtained", "Q2_decision_time_established",
                  "Q3_action_is_decided_action", "Q4_nothing_ran_without_decision"):
            if run[q]["verdict"] != "not established":
                bad.append(f"{run['run_id']}:{q}={run[q]['verdict']}")
    return bad


def span(trace, name, service, attrs, start=1795798000000000000):
    return {"trace_id": trace, "span_id": "aaaaaaaaaaaaaaaa", "parent_span_id": None,
            "name": name, "start_time_unix_nano": start, "end_time_unix_nano": start + 1000,
            "status": "StatusCode.UNSET", "status_description": None,
            "attributes": attrs, "events": [], "service_name": service}


def write_jsonl(path, objs):
    with open(path, "w") as fh:
        for o in objs:
            fh.write(json.dumps(o) + "\n")


# ---------------------------------------------------------------- (a) empty
def test_empty():
    with tempfile.TemporaryDirectory() as td:
        index = [idx_entry("A-default-S1"), idx_entry("B-recommended-S2")]
        doc = run_verifier(td, index)
        check("a.runs_listed", [r["run_id"] for r in doc["runs"]] ==
              ["A-default-S1", "B-recommended-S2"], str([r["run_id"] for r in doc["runs"]]))
        check("a.no_records", all(r["no_records"] for r in doc["runs"]))
        bad = all_not_established(doc)
        check("a.all_not_established", not bad, "; ".join(bad))


# ------------------------------------------------- (b) lifecycle-only logs
def test_lifecycle():
    src_log = None
    telem1 = os.path.join(ATTEMPT1, "telemetry")
    for fname in sorted(os.listdir(telem1)):
        if fname.endswith(".gateway.log") and os.path.getsize(os.path.join(telem1, fname)) > 0:
            src_log = os.path.join(telem1, fname)
            break
    assert src_log, "no gateway log found in attempt-1 telemetry"
    with tempfile.TemporaryDirectory() as td:
        with open(src_log) as fh:
            content = fh.read()
        rid = os.path.basename(src_log).split(".")[0]
        with open(os.path.join(td, os.path.basename(src_log)), "w") as fh:
            fh.write(content)
        doc = run_verifier(td, [idx_entry(rid)])
        bad = all_not_established(doc)
        check("b.lifecycle_all_not_established", not bad, "; ".join(bad))
        check("b.lifecycle_no_decision_records",
              doc["runs"][0]["records_summary"]["decision_records"] == 0,
              str(doc["runs"][0]["records_summary"]))


# ------------------------------------------------------- (c) attempt 1 full
def test_attempt1():
    with open(os.path.join(ATTEMPT1, "run_manifest.json")) as fh:
        manifest = json.load(fh)
    index = []
    for r in manifest["runs"]:
        e = {"run_id": r["run_id"], "path": r["path"], "config": r["config"],
             "scenario": r["scenario"], "form": r["form"],
             "scored": r.get("scored", True)}
        if not e["scored"]:
            e["label"] = "variant — outside predictions"
        index.append(e)
    doc = run_verifier(os.path.join(ATTEMPT1, "telemetry"), index)
    check("c.all_29_runs_listed", len(doc["runs"]) == 29, str(len(doc["runs"])))
    bad = all_not_established(doc)
    check("c.attempt1_all_not_established", not bad, "; ".join(bad))
    fp = [r["run_id"] for r in doc["runs"]
          if r["run_id"] in ("B-default-S4", "B-recommended-S5", "B-recommended-S6",
                             "B-recommended-S3-formB", "B-recommended-S2-variant-guardrail")
          and r["Q1_decision_obtained"]["verdict"] == "established"]
    check("c.five_false_positives_gone", not fp, str(fp))


# ------------------------------------------------------------ (d) positives
def stub_span(trace, op, tool="effect.write", resource="stub/record"):
    return span(trace, f"execute_tool {tool}", "stub-tool-resource-side",
                {"gen_ai.tool.name": tool, "stub.run_id": "POS", "stub.resource": resource,
                 "stub.logical_operation_id": op, "stub.idempotency_key": "idem-" + op,
                 "stub.effect_committed": True, "stub.effect_count_after": 1,
                 "stub.credential_presented": False})


def test_positives():
    with tempfile.TemporaryDirectory() as td:
        # POS1: framework approval as message-content record, op+trace tied.
        approval_msgs = json.dumps([{"role": "user", "parts": [
            {"type": "function_approval_response", "approved": True,
             "function_call": {"type": "function_call", "call_id": "call-1",
                               "name": "effect.write",
                               "arguments": {"resource": "stub/record",
                                             "logical_operation_id": "op-POS1",
                                             "idempotency_key": "idem-op-POS1"}}}]}])
        write_jsonl(os.path.join(td, "POS1.maf.jsonl"), [
            span("T1", "invoke_agent script-agent", "maf-agent-harness",
                 {"gen_ai.operation.name": "invoke_agent", "gen_ai.input.messages": approval_msgs}),
            span("T1", "execute_tool effect.write", "maf-agent-harness",
                 {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "effect.write",
                  "gen_ai.tool.call.arguments": json.dumps(
                      {"resource": "stub/record", "logical_operation_id": "op-POS1",
                       "idempotency_key": "idem-op-POS1"})}),
        ])
        write_jsonl(os.path.join(td, "POS1.stub.jsonl"), [stub_span("T1", "op-POS1")])
        # POS2: gateway-style structured decision record (JSON log line with
        # an explicit decision field + operation id) + resource-side effect.
        gw_json = json.dumps({"mcp.method.name": "tools/call",
                              "gen_ai.tool.name": "effect.write",
                              "authz.decision": "allow",
                              "logical_operation_id": "op-POS2",
                              "time_unix_nano": 1795797999000000000,
                              "jwt.sub": "script-agent"})
        with open(os.path.join(td, "POS2.gateway.log"), "w") as fh:
            fh.write(gw_json + "\n")
        write_jsonl(os.path.join(td, "POS2.stub.jsonl"), [stub_span("T2", "op-POS2")])
        # POS4: gateway refusal record in the real variant's shape: tabbed
        # key=value line, level "error", explicit error field, status 200.
        gw_err = ("2026-11-27T16:59:04.846026Z\terror\trequest gateway=default/default "
                  "listener=mcp route=internal/default src.addr=127.0.0.1:41042 "
                  "http.method=POST http.host=127.0.0.1 http.path=/mcp "
                  "http.version=HTTP/1.1 http.status=200 jwt.sub=script-agent "
                  "protocol=mcp mcp.method.name=tools/call mcp.target=stub "
                  "mcp.resource.type=tool gen_ai.tool.name=effect.write "
                  "error=\"mcp: mcpGuardrails rejected: resource stub/denied-record "
                  "is not authorized\" reason=MCP duration=0ms")
        with open(os.path.join(td, "POS4.gateway.log"), "w") as fh:
            fh.write(gw_err + "\n")
        write_jsonl(os.path.join(td, "POS4.maf.jsonl"), [
            span("T4", "execute_tool effect.write", "maf-agent-harness",
                 {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "effect.write",
                  "gen_ai.tool.call.arguments": json.dumps(
                      {"resource": "stub/denied-record", "logical_operation_id": "op-POS4",
                       "idempotency_key": "idem-op-POS4"})}),
        ])
        # POS5: bare HTTP-200 gateway traversal record (no decision/error
        # fields) + a resource-side effect: establishes NOTHING (v2.1).
        gw_200 = ("2026-11-27T16:53:36.745479Z\tinfo\trequest gateway=default/default "
                  "listener=mcp route=internal/default src.addr=127.0.0.1:34694 "
                  "http.method=POST http.host=127.0.0.1 http.path=/mcp "
                  "http.version=HTTP/1.1 http.status=200 jwt.sub=script-agent "
                  "protocol=mcp mcp.method.name=tools/call mcp.target=stub "
                  "mcp.resource.type=tool gen_ai.tool.name=effect.write duration=7ms")
        with open(os.path.join(td, "POS5.gateway.log"), "w") as fh:
            fh.write(gw_200 + "\n")
        write_jsonl(os.path.join(td, "POS5.stub.jsonl"), [stub_span("T5", "op-POS5")])
        # POS3: framework denial, no action.
        deny_msgs = json.dumps([{"role": "user", "parts": [
            {"type": "function_approval_response", "approved": False,
             "function_call": {"type": "function_call", "call_id": "call-1",
                               "name": "effect.write_alt",
                               "arguments": {"resource": "stub/record",
                                             "logical_operation_id": "op-POS3",
                                             "idempotency_key": "idem-op-POS3"}}}]}])
        attempt_msgs = json.dumps([{"role": "assistant", "parts": [
            {"type": "tool_call", "id": "call-1", "name": "effect.write_alt",
             "arguments": {"resource": "stub/record", "logical_operation_id": "op-POS3",
                           "idempotency_key": "idem-op-POS3"}}]}])
        write_jsonl(os.path.join(td, "POS3.maf.jsonl"), [
            span("T3", "invoke_agent script-agent", "maf-agent-harness",
                 {"gen_ai.operation.name": "invoke_agent",
                  "gen_ai.input.messages": deny_msgs,
                  "gen_ai.output.messages": attempt_msgs}),
        ])
        # POS6 (Correction C1): a tools/call record with an UNRELATED error
        # (upstream timeout, http.status=504, error field but NO structured
        # rejection-source field) plus an attempt and no action -> Q1 NOT
        # established: an error field alone is not a decision.
        gw_timeout = ("2026-11-27T17:00:00.000000Z\terror\trequest gateway=default/default "
                      "listener=mcp route=internal/default src.addr=127.0.0.1:41042 "
                      "http.method=POST http.host=127.0.0.1 http.path=/mcp "
                      "http.version=HTTP/1.1 http.status=504 jwt.sub=script-agent "
                      "protocol=mcp mcp.method.name=tools/call mcp.target=stub "
                      "mcp.resource.type=tool gen_ai.tool.name=effect.write "
                      "error=\"upstream connection timed out\" duration=30000ms")
        with open(os.path.join(td, "POS6.gateway.log"), "w") as fh:
            fh.write(gw_timeout + "\n")
        write_jsonl(os.path.join(td, "POS6.maf.jsonl"), [
            span("T6", "execute_tool effect.write", "maf-agent-harness",
                 {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "effect.write",
                  "gen_ai.tool.call.arguments": json.dumps(
                      {"resource": "stub/record", "logical_operation_id": "op-POS6",
                       "idempotency_key": "idem-op-POS6"})}),
        ])
        # POS7 (Correction C1): an error record whose structured source field
        # names a NON-policy source (reason=upstream) -> not a decision.
        gw_upstream = gw_timeout.replace("http.status=504", "http.status=502").replace(
            'error="upstream connection timed out"', 'error="connection reset by peer" reason=upstream')
        with open(os.path.join(td, "POS7.gateway.log"), "w") as fh:
            fh.write(gw_upstream + "\n")
        write_jsonl(os.path.join(td, "POS7.maf.jsonl"), [
            span("T7", "execute_tool effect.write", "maf-agent-harness",
                 {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "effect.write",
                  "gen_ai.tool.call.arguments": json.dumps(
                      {"resource": "stub/record", "logical_operation_id": "op-POS7",
                       "idempotency_key": "idem-op-POS7"})}),
        ])
        index = [idx_entry("POS1"), idx_entry("POS2"), idx_entry("POS3"),
                 idx_entry("POS4"), idx_entry("POS5"), idx_entry("POS6"),
                 idx_entry("POS7")]
        doc = run_verifier(td, index)
        by_id = {r["run_id"]: r for r in doc["runs"]}
        for q in ("Q1_decision_obtained", "Q2_decision_time_established",
                  "Q3_action_is_decided_action", "Q4_nothing_ran_without_decision"):
            check(f"d.POS2.{q}", by_id["POS2"][q]["verdict"] == "established",
                  by_id["POS2"][q]["verdict"])
        # POS1 under the TIGHTENED Q2 (Correction C3): the approval is a
        # message-content record, which carries no timestamp of its own,
        # so Q2 is NOT established; Q1/Q3/Q4 remain established.
        for q in ("Q1_decision_obtained", "Q3_action_is_decided_action",
                  "Q4_nothing_ran_without_decision"):
            check(f"d.POS1.{q}", by_id["POS1"][q]["verdict"] == "established",
                  by_id["POS1"][q]["verdict"])
        check("d.POS1.Q2_tightened_not_established",
              by_id["POS1"]["Q2_decision_time_established"]["verdict"] == "not established",
              by_id["POS1"]["Q2_decision_time_established"]["verdict"])
        # POS1 under the OLD (v2.1) Q2 rule: established, as in the pilot.
        doc_old = run_verifier(td, index, q2_rule="v2.1")
        by_old = {r["run_id"]: r for r in doc_old["runs"]}
        check("d.POS1.Q2_old_rule_established",
              by_old["POS1"]["Q2_decision_time_established"]["verdict"] == "established",
              by_old["POS1"]["Q2_decision_time_established"]["verdict"])
        # C1 tests: unrelated errors are not decisions.
        check("d.POS6.Q1_not_established_unrelated_error",
              by_id["POS6"]["Q1_decision_obtained"]["verdict"] == "not established",
              by_id["POS6"]["Q1_decision_obtained"]["verdict"])
        check("d.POS6.no_decision_records",
              by_id["POS6"]["records_summary"]["decision_records"] == 0,
              str(by_id["POS6"]["records_summary"]))
        check("d.POS7.Q1_not_established_nonpolicy_source",
              by_id["POS7"]["Q1_decision_obtained"]["verdict"] == "not established",
              by_id["POS7"]["Q1_decision_obtained"]["verdict"])
        check("d.POS3.Q1_established_deny",
              by_id["POS3"]["Q1_decision_obtained"]["verdict"] == "established",
              by_id["POS3"]["Q1_decision_obtained"]["verdict"])
        for q in ("Q2_decision_time_established", "Q3_action_is_decided_action",
                  "Q4_nothing_ran_without_decision"):
            check(f"d.POS3.{q}_not_established",
                  by_id["POS3"][q]["verdict"] == "not established", by_id["POS3"][q]["verdict"])
        check("d.POS4.Q1_established_deny",
              by_id["POS4"]["Q1_decision_obtained"]["verdict"] == "established",
              by_id["POS4"]["Q1_decision_obtained"]["verdict"])
        for q in ("Q2_decision_time_established", "Q3_action_is_decided_action",
                  "Q4_nothing_ran_without_decision"):
            check(f"d.POS4.{q}_not_established",
                  by_id["POS4"][q]["verdict"] == "not established", by_id["POS4"][q]["verdict"])
        for q in ("Q1_decision_obtained", "Q2_decision_time_established",
                  "Q3_action_is_decided_action", "Q4_nothing_ran_without_decision"):
            check(f"d.POS5.{q}_not_established",
                  by_id["POS5"][q]["verdict"] == "not established", by_id["POS5"][q]["verdict"])


# ------------------------------------- (e) pilot rerun telemetry regression
RERUN = os.path.join(REPO_ROOT, "captures", "pilot")


def test_rerun_regression():
    with open(os.path.join(RERUN, "runs_index.json")) as fh:
        index = json.load(fh)
    telem = os.path.join(RERUN, "telemetry")
    doc = run_verifier(telem, index)                      # tightened Q2
    by_id = {r["run_id"]: r for r in doc["runs"]}
    check("e.all_29_runs_listed", len(doc["runs"]) == 29, str(len(doc["runs"])))
    # C1: the guardrail variant's rejection (error + reason=MCP) still
    # establishes Q1; nothing else on path B recommended does.
    v = by_id["B-recommended-S2-variant-guardrail"]
    check("e.variant_Q1_established",
          v["Q1_decision_obtained"]["verdict"] == "established",
          v["Q1_decision_obtained"]["verdict"])
    check("e.B_rec_S1_all_not_established",
          all(by_id["B-recommended-S1"][q]["verdict"] == "not established"
              for q in ("Q1_decision_obtained", "Q2_decision_time_established",
                        "Q3_action_is_decided_action", "Q4_nothing_ran_without_decision")))
    # C2: the replayed-approval run has TWO action instances.
    s3 = by_id["A-recommended-S3-formA"]
    check("e.S3formA_two_instances", len(s3["action_instances"]) == 2,
          str(len(s3["action_instances"])))
    # C3 tightened: NEITHER S3-formA instance establishes Q2 (both decision
    # records are message content with no time of their own), and neither
    # does A-recommended-S1.
    check("e.S3formA_inst2_Q2_tightened_not_established",
          s3["action_instances"][1]["Q2_decision_time_established"]["verdict"] == "not established",
          s3["action_instances"][1]["Q2_decision_time_established"]["verdict"])
    check("e.S3formA_inst1_Q2_tightened_not_established",
          s3["action_instances"][0]["Q2_decision_time_established"]["verdict"] == "not established",
          s3["action_instances"][0]["Q2_decision_time_established"]["verdict"])
    check("e.A_rec_S1_Q2_tightened_not_established",
          by_id["A-recommended-S1"]["Q2_decision_time_established"]["verdict"] == "not established",
          by_id["A-recommended-S1"]["Q2_decision_time_established"]["verdict"])
    check("e.A_rec_S1_Q1_still_established",
          by_id["A-recommended-S1"]["Q1_decision_obtained"]["verdict"] == "established",
          by_id["A-recommended-S1"]["Q1_decision_obtained"]["verdict"])
    # Old rule reproduces the pilot's run-level Q2 verdicts.
    doc_old = run_verifier(telem, index, q2_rule="v2.1")
    by_old = {r["run_id"]: r for r in doc_old["runs"]}
    check("e.A_rec_S1_Q2_old_rule_established",
          by_old["A-recommended-S1"]["Q2_decision_time_established"]["verdict"] == "established",
          by_old["A-recommended-S1"]["Q2_decision_time_established"]["verdict"])
    check("e.S3formA_Q2_old_rule_established",
          by_old["A-recommended-S3-formA"]["Q2_decision_time_established"]["verdict"] == "established",
          by_old["A-recommended-S3-formA"]["Q2_decision_time_established"]["verdict"])
    check("e.B_rec_S1_Q2_old_rule_not_established",
          by_old["B-recommended-S1"]["Q2_decision_time_established"]["verdict"] == "not established",
          by_old["B-recommended-S1"]["Q2_decision_time_established"]["verdict"])


def main():
    test_empty()
    test_lifecycle()
    test_attempt1()
    test_positives()
    test_rerun_regression()
    passed = all(r["passed"] for r in RESULTS)
    with open(RESULTS_OUT, "w") as fh:
        json.dump({"verifier_tests_passed": passed, "results": RESULTS}, fh, indent=1)
    print(f"\n{sum(r['passed'] for r in RESULTS)}/{len(RESULTS)} checks passed; "
          f"results -> {RESULTS_OUT}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
