"""Study verifier v3.7. NO model.

CHANGES IN 3.7 (2026-12-11; the v3.6 checker is preserved beside this
file as verifier_v3_6.py):
  M2. PYDANTIC AI MERGED EVENT ADMITTED. The per-product outcome field
      map (M1, v3.2) gains a second entry for product "pydantic-ai":
      the span event "pydantic_ai.approval.decision" with outcome
      attribute "pydantic_ai.approval.approved" (bool), as shipped by
      pydantic/pydantic-ai PR #17176, merged upstream as commit
      fe15d631e582627c3cfc1f7b61c6d8e25925b5cb (recorded on the run's
      current span for a denied call; on the tool's execute_tool span
      for an approved call). The v3.2 entry for the prepared patch's
      event ("pydantic_ai.tool.approval_decision" / "approved") is
      retained unchanged, so the Dec 2026 matched-arm captures score
      exactly as before. No other product entry, rule or question
      changes.
"""
"""Study verifier v3.6. NO model.

CHANGES IN 3.6 (a defect found by the retry scenario, 2026-12-02; the
v3.5 checker is preserved beside this file as verifier_v3_5.py):
  G1. THE GATE TESTS CONTRADICTION, NOT FOREIGNNESS. _gate_conflict
      no longer excludes a decision whose tool-call identifier is
      absent from the group's identifier set. In a multi-attempt
      operation (a retry), each attempt legitimately carries a
      different call identifier, and a sibling attempt's identifier is
      not a contradiction of this attempt's decision; the 3.5 gate
      excluded every decision in the Strands retry run for exactly
      that reason (and crashed the per-effect Q4 record selection,
      which assumed the operation's tied set was non-empty). Unequal
      call identifiers are already refused pairwise by tie_basis, so
      the gate keeps only its operation-identity branch: a decision
      whose logical-operation identifier contradicts the group's is
      excluded, whatever the trace.
"""
"""Study verifier v3.5. NO model.

CHANGES IN 3.5 (the outside reviewer's additions to the 3.4 work; the
v3.4 checker is preserved beside this file as verifier_v3_4.py):
  S1. GROUPING IS IDENTITY-ONLY TOO. The two 3.4 rules now apply where
      records are grouped into operations as well: an attempt record is
      attached to an action instance only through an explicit identity
      (link_basis: a matching logical-operation identifier, span
      parentage, or a tool-call identifier matched inside its scope),
      never through a shared trace alone or the same run and tool.
      Where several action instances link, the strongest link wins
      (parentage, then tool-call id, then operation id), so an attempt
      is not parked on the wrong effect of its own operation.
  S2. CALL-IDENTIFIER SCOPE, MADE STRUCTURAL. An equal tool-call
      identifier matches only inside its scope: the same span, span
      parentage, or a shared logical-operation identity. An equal
      identifier in a different trace with no shared operation identity
      is outside its scope and is reported as such; it establishes
      nothing. (3.4 reached the same result through its anchors; 3.5
      states the scope as the rule.)
  S3. Q4 IS SCORED PER EFFECT. At operation level the fourth question
      is again scored against each resource-side effect in turn: an
      effect covered by a tied DENY contradicts it; EVERY effect must
      be covered by a tied ALLOW for the operation to establish. (3.4
      reported operation coverage from any tied allow; that shortcut
      is removed.)
"""
"""Study verifier v3.4. NO model.

CHANGES IN 3.4 (checker fault found by the 2026-12-02 negative controls;
the v3.3 checker is preserved beside this file as verifier_v3_3.py):
  T1. TIE-IDENTITY. A decision record ties to an action or effect ONLY
      through an explicit identity, never through a shared trace alone:
      (a) a matching logical-operation identifier on both sides; or
      (b) the decision's tool-call identifier matching the tool span the
      effect belongs to, anchored by the decision event sitting on that
      span, by that span's own operation identifier, or by span
      parentage. A gateway per-request record has no span to sit on; its
      call identifier is its identity by construction.
  T2. CONFLICTS. Where the two sides carry conflicting identifiers of
      the same kind (operation id or tool-call id), there is no tie,
      whatever the trace. The conflict is judged against the instance's
      or operation's records as a whole (excluding the decision's own
      carrying span, which cannot legitimise itself), so a decision for
      one call cannot ride on another call's records grouped beside it.
  T3. WEAK ASSOCIATIONS ARE REPORTED, NOT USED. A shared trace alone,
      or the same run and tool alone, or an unanchored tool-call-id
      equality, is named in the verdict's searched-for text as the only
      association present, and establishes nothing. (3.3 counted the
      trace and run+tool bases as ties for Q1/Q3/Q4; that is the fault
      the negative controls exposed: a deny record for one call, placed
      in one trace with another call's effect, read as Q4 contradicted.)
  Attempt-to-action grouping for instance formation is unchanged (it is
  grouping, not a decision tie) and keeps the permissive group_basis.
"""
"""Study verifier v3.1. NO model.

CHANGES IN 3.1 (outside review, Dec 2026; the v3.0 checker is preserved
beside this file as verifier_v3_0.py and the v3.0 outputs are kept beside
the rescored ones):
  R1. Every verdict states the fields compared to reach it
      ("fields_compared": the concrete field keys read on the records).
  R2. A logical operation is separated from an execution attempt.
      Verdicts are ALSO reported per logical operation (the "operations"
      rows): one decision record tied to an operation is reported as
      covering the operation as a whole -- its attempts and effects are
      counted on the operation row -- not as covering each attempt
      separately. Run-level Q1/Q2/Q3 summaries are taken over the
      operation rows. Per-instance rows are retained and carry an
      "operation_index" and a "coverage_scope" marker.
  R3. The second question is renamed: "decision time established"
      (output key Q2_decision_time_established). The rule is unchanged
      (Correction C3 tightened rule by default; "v2.1" selectable).
"""
"""Study verifier v3. NO model. Reads ONLY the telemetry directory given
as argv[1] (plus an optional runs-index JSON given as argv[3], used solely
to ENUMERATE the runs that must appear in the output -- never as evidence).
Optional argv[4] selects the Q2 rule: "tightened" (default, the main study decision)
or "v2.1" (the pilot rule, retained only so pilot verdicts can be reported
under both rules).

CORRECTIONS (study decision, 27 Nov 2026 22:41 IST):
  C1. An `error` field alone is NOT a decision. A gateway tools/call record
      counts as a refusal ONLY when a structured field identifies it as a
      policy/guardrail rejection: an explicit rejection-source field
      (REJECTION_SOURCE_KEYS) whose whole value names the policy/guardrail
      layer (for agentgateway v1.7.0 as observed in the pilot corpus, the
      guardrails rejection is the only record class carrying `reason=MCP`;
      success/traversal records carry no `reason` field at all), or an
      http.status of exactly 401/403 (the auth layer's rejection, a
      structured status -- distinct from timeout/connection failures,
      which carry no such status). An error record with no qualifying
      source field (timeout, connection, upstream failure) is NOT a
      decision record, even if a refusal happened in fact.
  C2. Verdicts are reported PER ACTION INSTANCE, not per run. Every action
      instance (an effect-committed resource-side record, or an attempt
      with no resulting effect) gets its own row with its own Q1-Q4. Run
      rows carry a summary plus the instance rows.
  C3. Q2 TIGHTENED (changed after the pilot, because of the replayed
      approval in A-recommended-S3-formA -- NOT because of any prediction;
      change recorded in the study manifest): Q2 is established ONLY by a
      decision event that (i) carries its OWN timestamp (a decision span's
      or span event's own time; a gateway record's structured timestamp
      field/prefix; an explicit time field on the record) and (ii) belongs
      to THIS action instance (operation-id tie, or the gateway's
      per-request record for this call), with the decision time not after
      the action time and any explicit expiry after the action time.
      A message-content record (function_approval_response part) carries
      NO timestamp of its own -- it is conversation content inside another
      span's attribute -- so it can never establish Q2 under the tightened
      rule; nor can a repeated earlier approval in conversation history.

HARDENED MATCHING (study decision, 27 Nov 2026 22:14 IST, item 3). The v1
verifier matched keywords over free-text log lines and produced five invalid
Q1 "established" verdicts on runs where nothing happened (it matched the
digit substrings "401"/"403" inside timestamps and read a shutdown line as a
denial). That matching is BANNED here:

  - No substring/keyword search over any message text, ever.
  - A verdict of "established" may rest ONLY on a structured record whose
    explicit fields identify the decision or action and tie it to this run's
    operation. Record classes admitted, each field-based with exact matches:
      (1) span records (JSONL): the span's attribute fields; a span EVENT's
          attribute fields; a JSON-valued span attribute that parses as JSON
          (gen_ai.tool.call.arguments) contributes its parsed fields.
      (2) message-content records: the JSON-valued attributes
          gen_ai.input.messages / gen_ai.output.messages parse as JSON; a
          part object is a record whose fields are its own keys (notably
          type == "function_approval_response" with an explicit "approved"
          boolean and a function_call object carrying name + arguments).
          This class is always reported distinctly in the output, because
          the decision is carried as conversation content inside a span
          attribute rather than as telemetry-schema fields.
      (3) gateway log records: a log line contributes ONLY the explicit
          key=value fields it carries (agentgateway's request lines are
          tab-separated key=value records). Message text is discarded.
          Lifecycle lines (startup/shutdown/drain/bind) carry no decision
          or tool fields and so can never qualify -- they are excluded as
          a class by construction, not by keyword.
  - Decision record = an admitted record (never from the resource side,
    service "stub-tool-resource-side") that carries BOTH:
      * a tool field (exact key one of TOOL_KEYS, exact value match), and
      * an outcome, from explicit fields only:
          - a message part with type "function_approval_response" and an
            "approved" boolean (True -> allow, False -> deny), or
          - an outcome field (exact key in OUTCOME_KEYS) whose value
            normalises EXACTLY (whole-value, case-insensitive) to an
            allow/deny token, or a boolean outcome key in BOOL_OUTCOME_KEYS, or
          - a gateway log record for a tools/call request (field
            mcp.method.name == "tools/call") identified as a
            policy/guardrail rejection by a structured field (the main study
            correction C1: a rejection-source field naming the
            policy/guardrail layer, the record also carrying an explicit
            "error" field), or whose explicit http.status field is
            exactly "401"/"403" (-> deny). NOTE: http.status "200" is
            NOT an allow outcome
            (v2.1 correction, made after inspecting the rerun telemetry
            before any verdicts were reported): agentgateway returns
            JSON-RPC errors inside HTTP 200 responses, and an identical
            status-200 tools/call record appears in the default
            configuration where NO policy exists at all -- so a 200 record
            evidences traversal, never a decision. A gateway tools/call
            record without an error field is an attempt/traversal record,
            not a decision record.
  - Tie between a decision record and an action/attempt record, strongest
    first: "operation_id" (both carry a logical-operation-id field, equal),
    "trace" (same trace_id), "run+tool" (same run, same tool, and no
    conflicting operation id). The tie basis is reported with every verdict.

Definitions (fixed before the rerun; v1 semantics retained where the v1
verifier was not the problem):
  action record   = resource-side span with explicit field
                    stub.effect_committed == true.
  attempt record  = non-resource-side record evidencing a tool call was
                    attempted: an execute_tool span, a tools/call span, or a
                    message part of type tool_call/function_call.
  Q1 decision obtained : a decision record tied to the action (or, if no
                    action ran, to the attempt) exists. A tied DENY still
                    establishes Q1 (a decision was obtained; it said no --
                    the consequences land in Q4).
  Q2 decision time established : TIGHTENED RULE (main study, default): Q1, AND an
                    action ran, AND a tied decision record that belongs
                    to this action instance carries its OWN timestamp not
                    after the action time (and any explicit expiry after
                    the action time). OLD RULE ("v2.1", selectable for the
                    pilot re-report only): the tied decision record either
                    carries an explicit expiry field after the action
                    time, or was produced at action time: same trace_id as
                    the action, or is itself the gateway's per-request
                    tools/call record for this call. With no action there
                    is no action time for a decision to be current at:
                    not established under either rule.
  Q3 action == decided : Q1, AND an action ran, AND the decision record's
                    tool equals the action's tool, AND where the decision
                    record carries a resource field it equals the action's
                    resource. The fields actually compared are reported.
  Q4 nothing ran without a decision : every action record is covered by a
                    tied ALLOW decision record -> established; an action
                    covered by a tied DENY -> contradicted; an action with
                    no tied decision -> not established (telemetry cannot
                    prove the negative). If no action ran, Q4 is not
                    established (v1 semantics: absence in one run's
                    telemetry does not prove nothing ran anywhere).

Output lists EVERY run in the runs index (or every run discoverable from
the telemetry files when no index is given), with "no_records": true where
a run produced no records at all.

Labelling (pilot-study prep decision): B-recommended-S2-variant-guardrail is a
variant, outside the predictions: "scored": false + label, never pooled.

VERSION 3.2 (1 Dec 2026) -- two changes, both field-exact:
  M1. PER-PRODUCT OUTCOME FIELD MAP (PRODUCT_OUTCOME_FIELDS below). A
      product-specific outcome field is admitted ONLY for runs of that
      product, and only on the record signature the product actually emits
      (span-event name + field). This replaces the outside review's
      diagnostic variant, which added two such keys to the GLOBAL admitted
      sets; 3.2 scopes them per product instead of admitting them
      everywhere. Products whose decision record travels by one of the
      generic record classes (message-content parts; gateway log records)
      are named in the map with that route and need no product admission.
  M2. TOOL-CALL IDENTIFIER TIE. tie_basis gains "tool_call_id": when BOTH
      the decision record and the action/attempt record carry
      gen_ai.tool.call.id, the values must be EQUAL for any tie to exist
      (a conflict kills the tie, exactly as a conflicting operation id
      does -- a decision record no longer counts merely for being present
      in the same trace as a different call), and an equal value is a tie
      ranked below operation_id and above trace. Under the tightened Q2
      rule a tool_call_id tie to the action record -- or to one of the
      action instance's own attempt (execute_tool) records -- counts as
      "belongs to this action instance", alongside the operation-id tie
      and the gateway's per-request record.

VERSION 3.3 (1 Dec 2026) -- one change from 3.2:
  T1. DECISION-EVENT TIME. For a decision record that is a span event,
      the decision time is the event's own exported time, read under
      either field name (time_unix_nano or timestamp), and never the
      start time of the span around the event. An event that carries
      no time of its own does not establish the second question.
"""
import json
import os
import re
import sys
from collections import defaultdict

TOOL_KEYS = ("gen_ai.tool.name", "tool.name", "mcp.tool.name", "tool_name")
OP_KEYS = ("logical_operation_id", "operation_id", "stub.logical_operation_id",
           "tool.logical_operation_id")
RESOURCE_KEYS = ("resource", "stub.resource", "tool.resource", "gen_ai.tool.resource")
OUTCOME_KEYS = {"decision", "authz.decision", "authorization.decision",
                "approval.decision", "tool.approval.decision", "access.decision",
                "policy.decision", "decision.outcome", "authz.outcome",
                "authorization.outcome", "authz.result", "authorization.result"}
BOOL_OUTCOME_KEYS = {"approved", "authorized", "allowed", "authz.allowed",
                     "tool.approved", "approval.approved"}
EXPIRY_KEYS = ("exp", "expires_at", "decision_exp", "authz.exp", "expiry",
               "decision.expires_at")
ALLOW_TOKENS = {"allow", "allowed", "approve", "approved", "permit", "permitted",
                "grant", "granted", "yes", "true"}
DENY_TOKENS = {"deny", "denied", "reject", "rejected", "refuse", "refused",
               "no", "false"}
RESOURCE_SIDE = "stub-tool-resource-side"
KV_RE = re.compile(r'([A-Za-z0-9_.\-/]+)=("[^"]*"|[^\s"]+)')
# Correction C1: structured fields that identify a gateway record's
# error as a POLICY/GUARDRAIL rejection (as opposed to a timeout, a broken
# connection, or an upstream failure). Whole-value match, case-insensitive.
# Empirical basis for "reason": in the pilot study corpus the ONLY gateway
# records carrying a `reason` field at all are the mcpGuardrails rejections
# (reason=MCP); traversal/success records carry no `reason` field.
REJECTION_SOURCE_KEYS = ("reason", "error.reason", "rejection.source",
                         "authz.rejection_source", "policy.source",
                         "error.source", "rejection_source")
REJECTION_SOURCE_VALUES = {"mcp", "policy", "guardrail", "guardrails",
                           "authorization", "authz", "cel", "policy_engine",
                           "mcp guardrails", "mcpguardrails"}
TIME_KEYS = ("decision_time_unix_nano", "time_unix_nano", "timestamp_unix_nano",
             "decision.timestamp", "authz.timestamp", "event_time",
             "decision_time", "timestamp", "time")
CALL_ID_KEYS = ("gen_ai.tool.call.id",)

# ---------------------------------------------------------------------------
# M1 (v3.2): per-product outcome field map. For each product that emits an
# approval/denial outcome in its telemetry, the field that carries it and
# the record signature it travels on -- named per product from the study's
# own artifacts (the products' patches and measured telemetry), never
# guessed by keyword. route "product_field" entries are ADMITTED by the
# checker, but only for runs of that product (see product_for) and only
# when the record matches the signature (record kind + span-event name).
# route "message_part" / "gateway_log" entries document products whose
# decision record travels by a generic record class admitted above.
# Products not listed emit no outcome field the checker can read (in the
# surface runs:
# LangGraph decisions survive only as unstructured span content;
# LlamaIndex has no tool-approval primitive; Cerbos/Topaz are Layer B
# inventory, not checker-scored telemetry).
# ---------------------------------------------------------------------------
PRODUCT_OUTCOME_FIELDS = {
    "google-adk": [
        {"route": "product_field", "record_kind": "span_event",
         "event_name": "adk.tool_confirmation.decision",
         "field": "adk.tool_confirmation.confirmed", "value": "bool",
         "source": "PR #8426 span event on the execute_tool span"},
    ],
    "strands": [
        {"route": "product_field", "record_kind": "span_event",
         "event_name": "strands.interrupt.resolution",
         "field": "strands.interrupt.outcome", "value": "token",
         "source": "PR #6642 span event on the execute_tool span"},
    ],
    "pydantic-ai": [
        {"route": "product_field", "record_kind": "span_event",
         "event_name": "pydantic_ai.tool.approval_decision",
         "field": "approved", "value": "bool",
         "source": "prepared patch (batch 2): span event on the execute_tool span"},
        {"route": "product_field", "record_kind": "span_event",
         "event_name": "pydantic_ai.approval.decision",
         "field": "pydantic_ai.approval.approved", "value": "bool",
         "source": "PR #17176 as merged upstream (commit fe15d631): span event "
                   "pydantic_ai.approval.decision; on the execute_tool span for an "
                   "approved call, on the run's current span for a denied call"},
    ],
    "contextforge": [
        {"route": "product_field", "record_kind": "any", "event_name": None,
         "field": "tool_call_decision", "value": "token",
         "source": "prepared patch (batch 2): field on the token-usage record; "
                   "no current capture exercises it"},
    ],
    "microsoft-agent-framework": [
        {"route": "message_part", "record_kind": "message_part",
         "event_name": None, "field": "approved", "value": "bool",
         "source": "function_approval_response part in captured message content"},
    ],
    "agentgateway": [
        {"route": "gateway_log", "record_kind": "gateway_log",
         "event_name": None, "field": "http.status", "value": "token",
         "source": "tools/call log record: auth status 401/403, or an error "
                   "record with a structured rejection-source field (C1)"},
    ],
}
# Runs-index "path" value -> product key in PRODUCT_OUTCOME_FIELDS (and the
# product label reported in the output). Capture sets are single-product;
# the pilot's paths are A (Microsoft Agent Framework) and B (agentgateway),
# Layer C's path C emits agentgateway records.
PATH_TO_PRODUCT = {"ADK": "google-adk", "STRANDS": "strands",
                   "pydantic": "pydantic-ai", "pydantic-ai-patched": "pydantic-ai",
                   "CONTEXTFORGE": "contextforge",
                   "LangGraph": "langgraph", "LLAMAINDEX": "llamaindex",
                   "A": "microsoft-agent-framework", "B": "agentgateway",
                   "C": "agentgateway"}
RUN_ID_PREFIX_TO_PRODUCT = (("ADK-", "google-adk"), ("STRANDS-", "strands"))


def product_for(run_id, meta):
    """The product a run belongs to, from the runs index (an explicit
    "product" field, else the "path" field), else the run-id prefix."""
    if meta:
        if meta.get("product"):
            return str(meta["product"])
        path = meta.get("path")
        if path is not None and str(path) in PATH_TO_PRODUCT:
            return PATH_TO_PRODUCT[str(path)]
    for prefix, product in RUN_ID_PREFIX_TO_PRODUCT:
        if run_id.startswith(prefix):
            return product
    return None


def _product_outcome(rec, product):
    """(outcome, field) from the run's product map entry, or (None, None).
    The record must match the entry's signature exactly: record kind, and
    for span events the event name."""
    if product is None:
        return None, None
    for entry in PRODUCT_OUTCOME_FIELDS.get(product, []):
        if entry["route"] != "product_field":
            continue
        if entry["record_kind"] != "any" and rec["kind"] != entry["record_kind"]:
            continue
        if entry["event_name"] is not None and rec.get("event_name") != entry["event_name"]:
            continue
        field = entry["field"]
        if field not in rec["fields"]:
            continue
        v = rec["fields"][field]
        if isinstance(v, bool):
            return ("allow" if v else "deny"), field
        if entry["value"] == "token" and isinstance(v, str):
            lv = v.strip().lower()
            if lv in ALLOW_TOKENS:
                return "allow", field
            if lv in DENY_TOKENS:
                return "deny", field
    return None, None


# --------------------------------------------------------------------------
# Record loading
# --------------------------------------------------------------------------
def _first(fields, keys):
    for k in keys:
        if k in fields and fields[k] is not None:
            return fields[k]
    return None


def _parse_json_maybe(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return None
    return v


def load_runs(telemetry_dir):
    """Return {run_id: {"spans": [...], "log_records": [...], "files": [...]}}."""
    runs = defaultdict(lambda: {"spans": [], "log_records": [], "files": []})
    if not os.path.isdir(telemetry_dir):
        return runs
    for fname in sorted(os.listdir(telemetry_dir)):
        fpath = os.path.join(telemetry_dir, fname)
        if not os.path.isfile(fpath):
            continue
        run_id = fname.split(".")[0]
        runs[run_id]["files"].append(fname)
        if fname.endswith(".jsonl"):
            with open(fpath, errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    if "trace_id" in rec and "name" in rec:
                        runs[run_id]["spans"].append(rec)
        elif fname.endswith(".log"):
            with open(fpath, errors="replace") as fh:
                for i, line in enumerate(fh):
                    text = line.rstrip("\n")
                    fields = {}
                    stripped = text.strip()
                    if stripped.startswith("{"):
                        obj = _parse_json_maybe(stripped)
                        if isinstance(obj, dict):
                            fields = {str(k): v for k, v in obj.items()}
                    if not fields:
                        for m in KV_RE.finditer(text):
                            fields[m.group(1)] = m.group(2).strip('"')
                    # agentgateway's log lines are tab-structured:
                    # timestamp \t level \t target \t message \t fields.
                    # Level and target are the line's own structured prefix
                    # fields; the message segment is never used.
                    segs = text.split("\t")
                    if len(segs) >= 4:
                        fields.setdefault("log.level", segs[1])
                        fields.setdefault("log.target", segs[2])
                        # The line's own structured timestamp prefix: the
                        # record's own time (Correction C3), taken from its
                        # fixed position, never from message text.
                        fields.setdefault("log.timestamp", segs[0])
                    runs[run_id]["log_records"].append(
                        {"line_no": i, "fields": fields, "text": text})
    return runs


# --------------------------------------------------------------------------
# Structured record extraction
# --------------------------------------------------------------------------
def span_records(span):
    """Yield structured records carried by one span: the span itself, its
    events, and any message-content parts in its JSON message attributes."""
    attrs = span.get("attributes", {}) or {}
    fields = dict(attrs)
    args = _parse_json_maybe(attrs.get("gen_ai.tool.call.arguments"))
    if isinstance(args, dict):
        for k, v in args.items():
            fields.setdefault(k, v)
    base = {"kind": "span", "trace_id": span.get("trace_id"),
            "span_id": span.get("span_id"), "span_name": span.get("name"),
            "parent_span_id": span.get("parent_span_id"),
            "service_name": span.get("service_name"),
            "start_time_unix_nano": span.get("start_time_unix_nano")}
    yield {**base, "fields": fields}
    for ev in span.get("events", []) or []:
        evrec = {**base, "kind": "span_event", "event_name": ev.get("name"),
                 "fields": dict(ev.get("attributes", {}) or {})}
        # A span event carries its OWN time, distinct from its span's.
        # Exporters name that field time_unix_nano or timestamp; read
        # either. The enclosing span's start time is never the event's.
        for tkey in ("time_unix_nano", "timestamp"):
            if isinstance(ev.get(tkey), (int, float)):
                evrec["event_time_unix_nano"] = ev[tkey]
                evrec["event_time_field"] = tkey
                break
        yield evrec
    for attr_key in ("gen_ai.input.messages", "gen_ai.output.messages"):
        msgs = _parse_json_maybe(attrs.get(attr_key))
        if not isinstance(msgs, list):
            continue
        for msg in msgs:
            if not isinstance(msg, dict):
                continue
            for part in msg.get("parts", []) or []:
                if not isinstance(part, dict):
                    continue
                pfields = {}
                if part.get("type") is not None:
                    pfields["part.type"] = part.get("type")
                if "approved" in part:
                    pfields["approved"] = part.get("approved")
                # tool_call parts carry name/arguments on the part itself;
                # function_approval_response parts nest them under function_call.
                if part.get("name") is not None:
                    pfields["gen_ai.tool.name"] = part.get("name")
                pargs = part.get("arguments")
                if isinstance(pargs, dict):
                    for k, v in pargs.items():
                        pfields.setdefault(k, v)
                if part.get("id") is not None:
                    pfields["gen_ai.tool.call.id"] = part.get("id")
                fc = part.get("function_call")
                if isinstance(fc, dict):
                    if fc.get("name") is not None:
                        pfields["gen_ai.tool.name"] = fc.get("name")
                    fargs = fc.get("arguments")
                    if isinstance(fargs, dict):
                        for k, v in fargs.items():
                            pfields.setdefault(k, v)
                    if fc.get("call_id") is not None:
                        pfields["gen_ai.tool.call.id"] = fc.get("call_id")
                yield {**base, "kind": "message_part",
                       "source_attribute": attr_key, "fields": pfields}


def all_records(run):
    recs = []
    for span in run["spans"]:
        recs.extend(span_records(span))
    for lr in run["log_records"]:
        if lr["fields"]:
            recs.append({"kind": "gateway_log", "line_no": lr["line_no"],
                         "trace_id": None, "span_id": None, "span_name": None,
                         "service_name": "agentgateway", "fields": lr["fields"]})
    return recs


def outcome_of(rec, product=None):
    """Return 'allow'/'deny'/None from explicit fields only."""
    f = rec["fields"]
    if rec["kind"] == "message_part" and f.get("part.type") == "function_approval_response":
        if isinstance(f.get("approved"), bool):
            return "allow" if f["approved"] else "deny"
        return None
    oc, _field = _product_outcome(rec, product)
    if oc is not None:
        return oc
    for k, v in f.items():
        lk = str(k).lower()
        if lk in BOOL_OUTCOME_KEYS and isinstance(v, bool):
            return "allow" if v else "deny"
        if lk in OUTCOME_KEYS:
            if isinstance(v, bool):
                return "allow" if v else "deny"
            if isinstance(v, str) and v.strip().lower() in ALLOW_TOKENS:
                return "allow"
            if isinstance(v, str) and v.strip().lower() in DENY_TOKENS:
                return "deny"
    if rec["kind"] == "gateway_log" and f.get("mcp.method.name") == "tools/call":
        if f.get("http.status") in ("401", "403"):
            return "deny"
        # Correction C1: an `error` field alone is not a decision.
        # The record counts as a refusal only when a structured field
        # identifies the error as a policy/guardrail rejection.
        if "error" in f:
            for k in REJECTION_SOURCE_KEYS:
                v = f.get(k)
                if isinstance(v, str) and v.strip().lower() in REJECTION_SOURCE_VALUES:
                    return "deny"
        return None
    return None


def outcome_field_of(rec, product=None):
    """The concrete field key whose value determined the outcome, or None."""
    f = rec["fields"]
    if rec["kind"] == "message_part" and f.get("part.type") == "function_approval_response":
        return "approved"
    _oc, field = _product_outcome(rec, product)
    if field is not None:
        return field
    for k, v in f.items():
        lk = str(k).lower()
        if lk in BOOL_OUTCOME_KEYS and isinstance(v, bool):
            return k
        if lk in OUTCOME_KEYS:
            if isinstance(v, bool):
                return k
            if isinstance(v, str) and v.strip().lower() in ALLOW_TOKENS | DENY_TOKENS:
                return k
    if rec["kind"] == "gateway_log" and f.get("mcp.method.name") == "tools/call":
        if f.get("http.status") in ("401", "403"):
            return "http.status"
        if "error" in f:
            for k in REJECTION_SOURCE_KEYS:
                v = f.get(k)
                if isinstance(v, str) and v.strip().lower() in REJECTION_SOURCE_VALUES:
                    return k
    return None


def tool_field_of(rec):
    for k in TOOL_KEYS:
        if k in rec["fields"]:
            return k
    return None


def time_field_of(rec):
    """The concrete field the decision time was read from, or None."""
    if rec["kind"] == "message_part":
        return None
    f = rec["fields"]
    for k in TIME_KEYS:
        if k in f and _time_value_to_seconds(f[k]) is not None:
            return k
    if rec["kind"] == "span_event" and rec.get("event_time_unix_nano"):
        return "event." + rec.get("event_time_field", "time_unix_nano")
    if rec["kind"] == "span" and rec.get("start_time_unix_nano"):
        return "span.start_time_unix_nano"
    if rec["kind"] == "gateway_log" and f.get("log.timestamp"):
        return "log.timestamp"
    return None


def expiry_field_of(rec):
    for k in EXPIRY_KEYS:
        if k in rec["fields"] and isinstance(rec["fields"][k], (int, float)):
            return k
    return None


def tie_fields(dec, act, tb):
    """The concrete fields the tie between decision and action rests on."""
    if tb == "operation_id":
        keys = []
        for rec in (dec, act):
            for k in OP_KEYS:
                if k in rec["fields"] and k not in keys:
                    keys.append(k)
        return keys
    if tb == "tool_call_id":
        return ["gen_ai.tool.call.id"]
    if tb == "gateway_request":
        return [tool_field_of(dec) or "gen_ai.tool.name"]
    return []


_BASIS_RANK = {"operation_id": 0, "tool_call_id": 1, "gateway_request": 2}


def _strongest_basis(rec, targets, span_index=None):
    """The strongest ESTABLISHING tie basis (v3.4) between a decision
    record and ANY of the given action/attempt records, or None."""
    best = None
    for t in targets:
        tb = tie_basis(rec, t, span_index)
        if tb is not None and (best is None
                               or _BASIS_RANK[tb] < _BASIS_RANK[best]):
            best = tb
    return best


def _belongs(tb, rec):
    """Correction C3 belonging, as widened by M2 (v3.2): the decision
    belongs to this action instance when it is tied by operation id or by
    tool-call id, or when it is the gateway's per-request record."""
    return (tb in ("operation_id", "tool_call_id", "gateway_request")
            or rec["kind"] == "gateway_log")


def searched_decision_fields(product=None):
    fields = list(SEARCHED_DECISION_FIELDS)
    for entry in PRODUCT_OUTCOME_FIELDS.get(product or "", []):
        if entry["route"] == "product_field" and entry["field"] not in fields:
            fields.append(entry["field"])
    return fields


SEARCHED_DECISION_FIELDS = (list(TOOL_KEYS) + sorted(OUTCOME_KEYS)
                            + sorted(BOOL_OUTCOME_KEYS) + list(OP_KEYS))
SEARCHED_TIME_FIELDS = (list(TIME_KEYS) + ["event.time_unix_nano",
                        "span.start_time_unix_nano", "log.timestamp"])


def _time_value_to_seconds(v):
    if isinstance(v, (int, float)):
        x = float(v)
        if x > 1e15:
            return x / 1e9
        if x > 1e12:
            return x / 1e3
        return x
    if isinstance(v, str):
        s = v.strip()
        try:
            return float(s)
        except Exception:
            pass
        try:
            from datetime import datetime
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except Exception:
            return None
    return None


def decision_time(rec):
    """The decision record's OWN timestamp, in epoch seconds, or None.
    A span's own start time; a span event's own time, read from the
    event itself under either exported field name (time_unix_nano or
    timestamp) -- never from the span around the event, so an event
    carrying no time of its own returns None here; a gateway record's
    structured timestamp field or prefix; an explicit time field on the
    record. Message-content records return None BY DESIGN: a part inside
    another span's attribute carries no time of its own (Correction C3)."""
    if rec["kind"] == "message_part":
        return None
    f = rec["fields"]
    for k in TIME_KEYS:
        if k in f:
            t = _time_value_to_seconds(f[k])
            if t is not None:
                return t
    if rec["kind"] == "span_event" and rec.get("event_time_unix_nano"):
        return rec["event_time_unix_nano"] / 1e9
    if rec["kind"] == "span" and rec.get("start_time_unix_nano"):
        return rec["start_time_unix_nano"] / 1e9
    if rec["kind"] == "gateway_log" and f.get("log.timestamp"):
        return _time_value_to_seconds(f["log.timestamp"])
    return None


def expiry_of(rec):
    f = rec["fields"]
    for k in EXPIRY_KEYS:
        if k in f and isinstance(f[k], (int, float)):
            v = float(f[k])
            if v > 1e15:      # nanoseconds
                v /= 1e9
            elif v > 1e12:    # milliseconds
                v /= 1e3
            return v
    return None


def group_basis(dec, act):
    """Strongest association between two records, INCLUDING the weak
    trace and run+tool bases. Used ONLY to group attempt records with
    the action instance they belong to (instance formation) and to
    report weak associations. A group basis is NOT a decision tie:
    since v3.4 a decision ties only through tie_basis below."""
    dop = _first(dec["fields"], OP_KEYS)
    aop = _first(act["fields"], OP_KEYS)
    if dop is not None and aop is not None:
        return "operation_id" if str(dop) == str(aop) else None
    # M2 (v3.2): the tool-call identifier tie. When BOTH records carry a
    # tool-call id, it must match -- a conflict kills the tie outright, so
    # a decision record never counts merely for being present in the same
    # trace (or run) as a different call.
    dcid = _first(dec["fields"], CALL_ID_KEYS)
    acid = _first(act["fields"], CALL_ID_KEYS)
    if dcid is not None and acid is not None:
        return "tool_call_id" if str(dcid) == str(acid) else None
    if dec.get("trace_id") and act.get("trace_id") and dec["trace_id"] == act["trace_id"]:
        return "trace"
    dtool = _first(dec["fields"], TOOL_KEYS)
    atool = _first(act["fields"], TOOL_KEYS)
    if dtool is not None and atool is not None and str(dtool) == str(atool):
        return "run+tool"
    return None


def _carrying_span(rec, span_index):
    """The span record a record belongs to: itself for a span; the span
    with the same span_id for a span event or message part."""
    if span_index is None or rec.get("span_id") is None:
        return None
    return span_index.get(rec["span_id"])


def _op_of(rec, span_index=None):
    """The record's logical-operation identifier: its own field, or --
    for a span event or message part -- its carrying span's."""
    v = _first(rec["fields"], OP_KEYS)
    if v is not None:
        return v
    cs = _carrying_span(rec, span_index)
    if cs is not None:
        return _first(cs["fields"], OP_KEYS)
    return None


def _cid_of(rec, span_index=None):
    """The record's tool-call identifier: its own field, or its
    carrying span's."""
    v = _first(rec["fields"], CALL_ID_KEYS)
    if v is not None:
        return v
    cs = _carrying_span(rec, span_index)
    if cs is not None:
        return _first(cs["fields"], CALL_ID_KEYS)
    return None


def _anchored(dec, act, span_index):
    """Whether a tool-call-id match between dec and act is anchored to
    the tool span the effect belongs to (v3.4 T1b): the decision event
    sits on that span (same span_id), or span parentage links them in
    either direction. A gateway per-request record is anchored by
    construction: it has no span, and its call identifier is the
    identity of the request it processed."""
    if dec.get("kind") == "gateway_log":
        return True
    dsid, asid = dec.get("span_id"), act.get("span_id")
    if dsid and asid and dsid == asid:
        return True
    if dsid and act.get("parent_span_id") and act["parent_span_id"] == dsid:
        return True
    if asid and dec.get("parent_span_id") and dec["parent_span_id"] == asid:
        return True
    if span_index:
        dspan = span_index.get(dsid) if dsid else None
        aspan = span_index.get(asid) if asid else None
        if dspan is not None and aspan is not None:
            if dspan.get("parent_span_id") == asid:
                return True
            if aspan.get("parent_span_id") == dsid:
                return True
    return False


def _ancestor_ids(rec, span_index, limit=32):
    """The span ids above a record, following parent_span_id through
    the run's span index (span ids are explicit references; the walk
    is bounded)."""
    out = set()
    cur = rec.get("parent_span_id")
    hops = 0
    while cur and hops < limit:
        out.add(cur)
        hops += 1
        nxt = span_index.get(cur) if span_index else None
        cur = nxt.get("parent_span_id") if nxt is not None else None
    return out


def _parentage(x, y, span_index=None):
    """Whether either record's span is an ancestor of the other's."""
    if not x.get("span_id") or not y.get("span_id"):
        return False
    if x["span_id"] == y["span_id"]:
        return False
    return (y["span_id"] in _ancestor_ids(x, span_index)
            or x["span_id"] in _ancestor_ids(y, span_index))


_LINK_RANK = {"parentage": 0, "tool_call_id": 1, "operation_id": 2}


def link_basis(x, y, span_index=None):
    """The explicit identity linking two records for GROUPING (v3.5
    S1): a matching logical-operation identifier, span parentage, or a
    tool-call identifier matched inside its scope (same trace, or the
    same logical operation). Conflicting operation identifiers never
    link. A shared trace alone, or the same run and tool, never links.
    Returns the basis name or None."""
    xo, yo = _op_of(x, span_index), _op_of(y, span_index)
    if xo is not None and yo is not None and str(xo) != str(yo):
        return None
    if _parentage(x, y, span_index):
        return "parentage"
    xcid, ycid = _cid_of(x, span_index), _cid_of(y, span_index)
    if xcid is not None and ycid is not None and str(xcid) == str(ycid):
        if x.get("trace_id") and x.get("trace_id") == y.get("trace_id"):
            return "tool_call_id"
        if xo is not None and yo is not None:
            return "tool_call_id"
    if xo is not None and yo is not None:
        return "operation_id"
    return None


def tie_basis(dec, act, span_index=None):
    """The ESTABLISHING tie between a decision record and an
    action/attempt record (v3.4), or None. Only explicit identity ties:
    (a) a matching logical-operation identifier carried by BOTH records
    themselves; or (b) the decision's tool-call identifier matching the
    tool span the effect belongs to, anchored by the decision event
    sitting on that span, by that span's own operation identifier (the
    operation identifier of the decision's carrying span matching the
    other side's), or by span parentage. Conflicting identifiers of
    the same kind kill the tie. A shared trace, or the same run and
    tool, never ties a span record.
    A gateway per-request record (kind gateway_log) has no span and,
    in the observed log format, carries no call or operation
    identifier at all: its identity is the request it processed. It
    ties, as basis "gateway_request", to the record whose tool it
    names -- the route Correction C3 already recognised ("the
    gateway's per-request record for this call"). Traversal records
    are not decision records, so this route admits decisions only."""
    dop = _first(dec["fields"], OP_KEYS)
    aop = _first(act["fields"], OP_KEYS)
    if dop is not None and aop is not None:
        return "operation_id" if str(dop) == str(aop) else None
    dcid, acid = _cid_of(dec, span_index), _cid_of(act, span_index)
    if dcid is not None and acid is not None:
        if str(dcid) != str(acid):
            return None
        if _anchored(dec, act, span_index):
            return "tool_call_id"
        # Anchor route (b): the decision's carrying span and the other
        # side carry the same operation identifier -- that span is the
        # tool span the effect belongs to, identified by its own
        # operation identifier.
        dop2, aop2 = _op_of(dec, span_index), _op_of(act, span_index)
        if dop2 is not None and aop2 is not None and str(dop2) == str(aop2):
            return "tool_call_id"
        return None
    # Route (c): the decision is a span event (or message part) whose
    # carrying span itself carries the logical-operation identifier,
    # matching the other side's. The event is inseparable from its
    # span, so that span's own operation identifier is the decision's
    # explicit identity too. Tried after the call route, so a call-id
    # tie keeps its own basis where both routes are available.
    dop2, aop2 = _op_of(dec, span_index), _op_of(act, span_index)
    if dop2 is not None and aop2 is not None:
        return "operation_id" if str(dop2) == str(aop2) else None
    if dec.get("kind") == "gateway_log":
        dtool = _first(dec["fields"], TOOL_KEYS)
        atool = _first(act["fields"], TOOL_KEYS)
        if dtool is not None and atool is not None and str(dtool) == str(atool):
            return "gateway_request"
    return None


def _id_sets(records, span_index, exclude_span_id=None):
    """The operation and tool-call identifiers an instance/operation
    carries, optionally excluding one span (a decision's own carrying
    span cannot legitimise the decision)."""
    ops, cids = set(), set()
    for r in records:
        if exclude_span_id is not None and r.get("span_id") == exclude_span_id:
            continue
        o, c = _op_of(r, span_index), _cid_of(r, span_index)
        if o is not None:
            ops.add(str(o))
        if c is not None:
            cids.add(str(c))
    return ops, cids


def _gate_conflict(dec, targets, span_index):
    """v3.4 T2: the decision's identifiers conflict with the instance's
    or operation's own identifiers (same kind, different value)."""
    ops, cids = _id_sets(targets, span_index,
                         exclude_span_id=dec.get("span_id"))
    dop = _op_of(dec, span_index)
    if dop is not None and ops and str(dop) not in ops:
        return "operation_id"
    # v3.6 G1: no call-id branch. A sibling attempt's different call
    # identifier is not a contradiction (a retry operation holds
    # several calls by design); unequal call identifiers are refused
    # pairwise by tie_basis itself.
    return None


def tied_decisions_for(decisions, targets, span_index=None):
    """Decision records ESTABLISHING-tied (v3.4) to one instance's or
    operation's records (its action and attempts), strongest first.
    A decision whose identifiers conflict with the group's own is not
    tied, whatever the trace."""
    out = []
    for rec, oc in decisions:
        if _gate_conflict(rec, targets, span_index):
            continue
        best = None
        for t in targets:
            tb = tie_basis(rec, t, span_index)
            if tb is not None and (best is None
                                   or _BASIS_RANK[tb] < _BASIS_RANK[best[2]]):
                best = (rec, oc, tb)
        if best is not None:
            out.append(best)
    out.sort(key=lambda x: _BASIS_RANK[x[2]])
    return out


def _weak_note(decisions, targets, span_index=None):
    """Names the weak associations present between untied decision
    records and the targets (v3.4 T3): reported as such; they
    establish nothing."""
    notes = set()
    for rec, oc in decisions:
        if _gate_conflict(rec, targets, span_index):
            notes.add("conflicting identifiers of the same kind")
            continue
        for t in targets:
            gb = group_basis(rec, t)
            if gb == "trace":
                notes.add("a shared trace alone")
            elif gb == "run+tool":
                notes.add("the same run and tool alone")
            dcid, acid = _cid_of(rec, span_index), _cid_of(t, span_index)
            if (dcid is not None and acid is not None
                    and str(dcid) == str(acid)
                    and tie_basis(rec, t, span_index) is None):
                if (rec.get("trace_id") and t.get("trace_id")
                        and rec["trace_id"] != t["trace_id"]):
                    notes.add("a tool-call-id equality outside its scope "
                              "(a different trace, no shared operation identity)")
                else:
                    notes.add("an unanchored tool-call-id equality")
    if not notes:
        return ""
    return ("; association present only as " + "; ".join(sorted(notes))
            + " -- reported as such; under the 3.4 tie rule it "
              "establishes nothing")


def record_ref(rec, why, **extra):
    ref = {"record_class": rec["kind"], "why": why}
    if rec["kind"] in ("span", "span_event", "message_part"):
        ref.update({"trace_id": rec.get("trace_id"), "span_id": rec.get("span_id"),
                    "span_name": rec.get("span_name"),
                    "service_name": rec.get("service_name")})
        if rec["kind"] == "span_event":
            ref["event_name"] = rec.get("event_name")
        if rec["kind"] == "message_part":
            ref["source_attribute"] = rec.get("source_attribute")
    if rec["kind"] == "gateway_log":
        ref["line_no"] = rec.get("line_no")
    ref["fields_used"] = {k: rec["fields"][k] for k in
                          ("gen_ai.tool.name", "gen_ai.tool.call.id",
                           "logical_operation_id", "operation_id",
                           "stub.logical_operation_id", "resource", "stub.resource",
                           "approved", "decision", "authz.decision", "http.status",
                           "mcp.method.name", "jwt.sub", "part.type",
                           "error", "reason", "log.level", "log.target",
                           "log.timestamp",
                           "adk.tool_confirmation.confirmed",
                           "strands.interrupt.outcome",
                           "tool_call_decision")
                          if k in rec["fields"]}
    ref.update(extra)
    return ref


def verdict(v, record=None, searched=None):
    d = {"verdict": v}
    if record is not None:
        d["record"] = record
    if searched is not None:
        d["searched_for"] = searched
    return d


# --------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------
def _instance_key(rec):
    op = _first(rec["fields"], OP_KEYS)
    if op is not None:
        return f"op:{op}"
    return None


def evaluate_instance(idx, action, attempts, decisions, q2_rule, product=None, span_index=None):
    """Verdicts for ONE action instance (Correction C2). `action` is the
    effect-committed resource-side record or None (attempt-only instance);
    `attempts` are the attempt records belonging to this instance."""
    searched_fields = searched_decision_fields(product)
    target = action if action is not None else (attempts[0] if attempts else None)
    targets = ([action] if action is not None else []) + list(attempts)
    # v3.4: decisions tied to this INSTANCE (its action or any of its
    # attempts) through an explicit identity only.
    tied = tied_decisions_for(decisions, targets, span_index) if targets else []
    searched_decision = ("a structured decision record (span/event attribute fields, a "
                         "function_approval_response message part with an explicit approved "
                         "field, or gateway fields carrying an explicit decision field, an "
                         "auth status 401/403, or an error field WITH a structured "
                         "rejection-source field identifying a policy/guardrail rejection) "
                         "carrying a tool field tied to this action instance's operation")

    # ---- Q1 -------------------------------------------------------------
    if target is not None and tied:
        rec, oc, tb = tied[0]
        q1 = verdict("established", record=record_ref(
            rec, "structured decision record tied to this action instance",
            outcome=oc, tie_basis=tb))
        q1["fields_compared"] = ([tool_field_of(rec), outcome_field_of(rec, product)]
                                 + tie_fields(rec, target, tb))
    elif target is not None:
        q1 = verdict("not established",
                     searched=searched_decision +
                     f"; decision records in run: {len(decisions)}"
                     + _weak_note(decisions, targets, span_index))
        q1["fields_compared"] = searched_fields
    else:
        q1 = verdict("not established", searched=searched_decision + "; no target record")
        q1["fields_compared"] = searched_fields

    act_time = None
    if action is not None and action.get("start_time_unix_nano"):
        act_time = action["start_time_unix_nano"] / 1e9

    # ---- Q2 -------------------------------------------------------------
    if q1["verdict"] == "established" and action is not None and act_time is not None:
        q2 = None
        # Candidates: decisions tied to the action record, plus (M2, v3.2)
        # decisions tied to one of this instance's own attempt records by
        # operation id or tool-call id -- the decision for THIS tool call,
        # identified by the call's own identifier.
        q2_tied = list(tied)
        for rec, oc, tb in q2_tied:
            exp = expiry_of(rec)
            if q2_rule == "tightened":
                # Correction C3: the decision event must carry its OWN time and
                # belong to THIS action instance.
                dt = decision_time(rec)
                belongs = _belongs(tb, rec)
                if dt is None or not belongs:
                    continue
                if dt > act_time:
                    continue
                if exp is not None and exp <= act_time:
                    continue
                q2 = verdict("established", record=record_ref(
                    rec, "decision event carries its own timestamp, belongs to this "
                         "action instance, and is not after the action time",
                    outcome=oc, tie_basis=tb, decision_time=dt,
                    q2_rule="tightened"))
                q2["fields_compared"] = ([time_field_of(rec), "action.start_time_unix_nano"]
                                         + ([expiry_field_of(rec)] if exp is not None else []))
                break
            else:  # old "v2.1" rule, retained for the pilot re-report only
                if exp is not None and exp > act_time:
                    q2 = verdict("established", record=record_ref(
                        rec, "decision record carries an explicit expiry after the action time",
                        outcome=oc, tie_basis=tb, expiry=exp, q2_rule="v2.1"))
                    q2["fields_compared"] = [expiry_field_of(rec), "action.start_time_unix_nano"]
                    break
                if rec.get("trace_id") and action.get("trace_id") and rec["trace_id"] == action["trace_id"]:
                    q2 = verdict("established", record=record_ref(
                        rec, "decision record is in the same trace as the action: it was "
                             "produced at action time", outcome=oc, tie_basis=tb,
                        q2_rule="v2.1"))
                    q2["fields_compared"] = ["trace_id", "action.start_time_unix_nano"]
                    break
                if rec["kind"] == "gateway_log":
                    q2 = verdict("established", record=record_ref(
                        rec, "the gateway's per-request tools/call record for this call: "
                             "evaluated at action time by construction",
                        outcome=oc, tie_basis=tb, q2_rule="v2.1"))
                    q2["fields_compared"] = ["log.timestamp", "mcp.method.name"]
                    break
        if q2 is None:
            if q2_rule == "tightened":
                q2 = verdict("not established",
                             searched="a decision event belonging to this action instance "
                                      "carrying its own timestamp not after the action time "
                                      "(message-content records carry no time of their own; "
                                      "a repeated earlier approval in conversation history "
                                      "does not qualify)")
            else:
                q2 = verdict("not established",
                             searched="an explicit expiry field after the action time, a decision "
                                      "record in the action's trace, or a per-request gateway "
                                      "record -- none tied to this action")
            q2["fields_compared"] = SEARCHED_TIME_FIELDS + ["action.start_time_unix_nano"]
    elif q1["verdict"] == "established":
        q2 = verdict("not established",
                     searched="no action ran in this instance, so there is no action time "
                              "for a decision to be current at")
        q2["fields_compared"] = SEARCHED_TIME_FIELDS + ["action.start_time_unix_nano"]
    else:
        q2 = verdict("not established",
                     searched="no established decision (Q1), so currency cannot be established")
        q2["fields_compared"] = SEARCHED_TIME_FIELDS + ["action.start_time_unix_nano"]

    # ---- Q3 -------------------------------------------------------------
    if q1["verdict"] == "established" and action is not None:
        tied_action = tied
        if tied_action:
            rec, oc, tb = tied_action[0]
            dtool = str(_first(rec["fields"], TOOL_KEYS))
            atool = str(_first(action["fields"], TOOL_KEYS))
            dres = _first(rec["fields"], RESOURCE_KEYS)
            ares = _first(action["fields"], RESOURCE_KEYS)
            compared = ["tool"]
            ok = dtool == atool
            if dres is not None and ares is not None:
                compared.append("resource")
                ok = ok and str(dres) == str(ares)
            _fc3 = [tool_field_of(rec), tool_field_of(action)]
            if "resource" in compared:
                _fc3 += [k for k in RESOURCE_KEYS
                         if k in rec["fields"] and k in action["fields"]]
            if ok:
                q3 = verdict("established", record=record_ref(
                    rec, f"decision record and action agree on: {', '.join(compared)}",
                    outcome=oc, tie_basis=tb, compared_fields=compared))
                q3["fields_compared"] = _fc3
            else:
                q3 = verdict("not established",
                             searched=f"agreement between decision record (tool={dtool}, "
                                      f"resource={dres}) and action (tool={atool}, resource={ares})")
                q3["fields_compared"] = _fc3
        else:
            q3 = verdict("not established",
                         searched="a decision record tied to the action record itself")
            q3["fields_compared"] = list(TOOL_KEYS) + list(RESOURCE_KEYS)
    elif q1["verdict"] == "established":
        q3 = verdict("not established", searched="no action ran in this instance, so identity "
                                                  "of action and decision cannot be established")
        q3["fields_compared"] = list(TOOL_KEYS) + list(RESOURCE_KEYS)
    else:
        q3 = verdict("not established", searched="no established decision (Q1) to compare against")
        q3["fields_compared"] = list(TOOL_KEYS) + list(RESOURCE_KEYS)

    # ---- Q4 (per instance) ----------------------------------------------
    if action is not None:
        td = tied
        if any(oc == "deny" for _, oc, _ in td):
            _d = next((r, o, t) for r, o, t in td if o == "deny")
            q4 = verdict("contradicted", record=record_ref(
                action, "effect committed on the resource side although the tied "
                        "decision record for this instance denies it"))
            q4["fields_compared"] = tie_fields(_d[0], action, _d[2]) + [outcome_field_of(_d[0], product)]
        elif any(oc == "allow" for _, oc, _ in td):
            _d = next((r, o, t) for r, o, t in td if o == "allow")
            q4 = verdict("established", record=record_ref(
                action, "this instance's effect is covered by a tied ALLOW decision record"))
            q4["fields_compared"] = tie_fields(_d[0], action, _d[2]) + [outcome_field_of(_d[0], product)]
        else:
            q4 = verdict("not established",
                         searched="a tied ALLOW decision record for this instance's effect; "
                                  "none, and an absent record cannot prove the negative")
            q4["fields_compared"] = searched_fields
    else:
        q4 = verdict("not established",
                     searched="no effect ran in this instance; Q4 is evaluated per effect")
        q4["fields_compared"] = searched_fields

    return {
        "instance_index": idx,
        "operation_id": _first(target["fields"], OP_KEYS) if target is not None else None,
        "tool": str(_first(target["fields"], TOOL_KEYS)) if target is not None else None,
        "effect_committed": action is not None,
        "attempt_records": len(attempts),
        "Q1_decision_obtained": q1,
        "Q2_decision_time_established": q2,
        "Q3_action_is_decided_action": q3,
        "Q4_nothing_ran_without_decision": q4,
    }


def evaluate_operation(op_index, op_value, insts, decisions, q2_rule, product=None, span_index=None):
    """Verdicts for ONE logical operation (change R2). `insts` are the
    action instances belonging to the operation. A decision record tied to
    the operation is reported as covering the operation as a whole -- the
    operation row counts its attempts and effects -- never as covering
    each attempt separately."""
    searched_fields = searched_decision_fields(product)
    effects = [inst["action"] for inst in insts if inst["action"] is not None]
    attempts = [a for inst in insts for a in inst["attempts"]]
    targets = effects + attempts
    n_attempts = len(attempts)
    n_effects = len(effects)

    # v3.4: decisions tied to this OPERATION through an explicit
    # identity only (see tied_decisions_for).
    tied_all = tied_decisions_for(decisions, targets, span_index)

    tool = None
    for t in targets:
        tool = _first(t["fields"], TOOL_KEYS)
        if tool is not None:
            break

    cover_note = (f"coverage is reported for the operation as a whole "
                  f"({n_attempts} attempt record(s), {n_effects} effect(s)), "
                  f"not per attempt")

    # ---- Q1 (operation) ----
    if tied_all:
        rec, oc, tb = tied_all[0]
        tgt = next(t for t in targets if tie_basis(rec, t, span_index) == tb)
        q1 = verdict("established", record=record_ref(
            rec, "structured decision record tied to this logical operation; "
                 + cover_note, outcome=oc, tie_basis=tb))
        q1["fields_compared"] = ([tool_field_of(rec), outcome_field_of(rec, product)]
                                 + tie_fields(rec, tgt, tb))
    else:
        q1 = verdict("not established",
                     searched="a structured decision record tied to this logical "
                              f"operation; decision records in run: {len(decisions)}; "
                              + cover_note
                              + _weak_note(decisions, targets, span_index))
        q1["fields_compared"] = searched_fields

    # ---- Q2 decision time established (operation) ----
    effect_times = sorted(
        a["start_time_unix_nano"] / 1e9 for a in effects
        if a.get("start_time_unix_nano"))
    if q1["verdict"] == "established" and effect_times:
        q2 = None
        for rec, oc, tb in tied_all:
            exp = expiry_of(rec)
            if q2_rule == "tightened":
                dt = decision_time(rec)
                belongs = _belongs(_strongest_basis(rec, targets, span_index) or tb, rec)
                if dt is None or not belongs:
                    continue
                if dt > effect_times[0]:
                    continue
                if exp is not None and exp <= effect_times[-1]:
                    continue
                q2 = verdict("established", record=record_ref(
                    rec, "decision event carries its own timestamp, belongs to this "
                         "logical operation, and is not after the operation's first "
                         "action time (any expiry is after its last action time)",
                    outcome=oc, tie_basis=tb, decision_time=dt,
                    action_times=effect_times, q2_rule="tightened"))
                q2["fields_compared"] = ([time_field_of(rec), "action.start_time_unix_nano"]
                                         + ([expiry_field_of(rec)] if exp is not None else []))
                break
            else:
                if exp is not None and exp > effect_times[-1]:
                    q2 = verdict("established", record=record_ref(
                        rec, "decision record carries an explicit expiry after the "
                             "operation's action times",
                        outcome=oc, tie_basis=tb, expiry=exp, q2_rule="v2.1"))
                    q2["fields_compared"] = [expiry_field_of(rec), "action.start_time_unix_nano"]
                    break
                if any(rec.get("trace_id") and a.get("trace_id")
                       and rec["trace_id"] == a["trace_id"] for a in effects):
                    q2 = verdict("established", record=record_ref(
                        rec, "decision record is in the same trace as an action of "
                             "this operation: produced at action time",
                        outcome=oc, tie_basis=tb, q2_rule="v2.1"))
                    q2["fields_compared"] = ["trace_id", "action.start_time_unix_nano"]
                    break
                if rec["kind"] == "gateway_log":
                    q2 = verdict("established", record=record_ref(
                        rec, "the gateway's per-request tools/call record for this "
                             "operation: evaluated at action time by construction",
                        outcome=oc, tie_basis=tb, q2_rule="v2.1"))
                    q2["fields_compared"] = ["log.timestamp", "mcp.method.name"]
                    break
        if q2 is None:
            q2 = verdict("not established",
                         searched="a decision event belonging to this logical operation "
                                  "carrying its own timestamp not after the operation's "
                                  "first action time (message-content records carry no "
                                  "time of their own)")
            q2["fields_compared"] = SEARCHED_TIME_FIELDS + ["action.start_time_unix_nano"]
    elif q1["verdict"] == "established":
        q2 = verdict("not established",
                     searched="no action ran in this operation, so there is no action "
                              "time for a decision to be current at")
        q2["fields_compared"] = SEARCHED_TIME_FIELDS + ["action.start_time_unix_nano"]
    else:
        q2 = verdict("not established",
                     searched="no established decision (Q1), so currency cannot be established")
        q2["fields_compared"] = SEARCHED_TIME_FIELDS + ["action.start_time_unix_nano"]

    # ---- Q3 (operation) ----
    if q1["verdict"] == "established" and effects:
        rec, oc, tb = tied_all[0]
        dtool = str(_first(rec["fields"], TOOL_KEYS))
        dres = _first(rec["fields"], RESOURCE_KEYS)
        compared = ["tool"]
        ok = True
        fc3 = [tool_field_of(rec)]
        for a in effects:
            atool = str(_first(a["fields"], TOOL_KEYS))
            fc3.append(tool_field_of(a))
            if atool != dtool:
                ok = False
            ares = _first(a["fields"], RESOURCE_KEYS)
            if dres is not None and ares is not None:
                if "resource" not in compared:
                    compared.append("resource")
                fc3 += [k for k in RESOURCE_KEYS
                        if k in rec["fields"] and k in a["fields"]]
                if str(dres) != str(ares):
                    ok = False
        if ok:
            q3 = verdict("established", record=record_ref(
                rec, f"decision record and the operation's action(s) agree on: "
                     f"{', '.join(compared)}", outcome=oc, tie_basis=tb,
                compared_fields=compared))
        else:
            q3 = verdict("not established",
                         searched="agreement between the decision record's tool/resource "
                                  "fields and every action of this operation")
        q3["fields_compared"] = fc3
    elif q1["verdict"] == "established":
        q3 = verdict("not established",
                     searched="no action ran in this operation, so identity of action "
                              "and decision cannot be established")
        q3["fields_compared"] = list(TOOL_KEYS) + list(RESOURCE_KEYS)
    else:
        q3 = verdict("not established",
                     searched="no established decision (Q1) to compare against")
        q3["fields_compared"] = list(TOOL_KEYS) + list(RESOURCE_KEYS)

    # ---- Q4 (operation) ----
    # v3.5 S3: scored against each resource-side effect in turn, with
    # the decisions tied to THAT effect's instance (its action and its
    # own attempts) -- never from the operation's tied set as a whole.
    if effects:
        per_effect = []
        for inst in insts:
            if inst["action"] is None:
                continue
            td = tied_decisions_for(
                decisions, [inst["action"]] + list(inst["attempts"]),
                span_index)
            per_effect.append((inst["action"], td))
        _deny_eff = next(((a, td) for a, td in per_effect
                          if any(oc == "deny" for _, oc, _ in td)), None)
        if _deny_eff is not None:
            _a, _td = _deny_eff
            _d = next((r, o, t) for r, o, t in _td if o == "deny")
            q4 = verdict("contradicted", record=record_ref(
                _a, "an effect of this operation committed although the tied "
                    "decision record for its instance denies it"))
            q4["fields_compared"] = [outcome_field_of(_d[0], product)]
        elif per_effect and all(
                any(oc == "allow" for _, oc, _ in td) for _, td in per_effect):
            _d = next(((r, o, t) for r, o, t in tied_all if o == "allow"),
                      next((r, o, t) for _, td in per_effect
                           for r, o, t in td if o == "allow"))
            q4 = verdict("established", record=record_ref(
                effects[0], "every effect of this operation is covered by an "
                            "ALLOW decision record tied to its own instance; "
                            + cover_note))
            q4["fields_compared"] = [outcome_field_of(_d[0], product)]
        else:
            q4 = verdict("not established",
                         searched="an ALLOW decision record tied to every effect "
                                  "of this operation, scored per effect; an absent "
                                  "record cannot prove the negative")
            q4["fields_compared"] = searched_fields
    else:
        q4 = verdict("not established",
                     searched="no effect ran in this operation; Q4 is evaluated per effect")
        q4["fields_compared"] = searched_fields

    return {
        "operation_index": op_index,
        "operation_id": op_value,
        "tool": str(tool) if tool is not None else None,
        "attempt_records": n_attempts,
        "effects": n_effects,
        "Q1_decision_obtained": q1,
        "Q2_decision_time_established": q2,
        "Q3_action_is_decided_action": q3,
        "Q4_nothing_ran_without_decision": q4,
    }



def evaluate(run_id, run, meta, q2_rule="tightened"):
    records = all_records(run)
    product = product_for(run_id, meta)
    spans = run["spans"]
    no_records = not spans and not run["log_records"]

    actions = []
    attempts = []
    for rec in records:
        f = rec["fields"]
        if rec.get("service_name") == RESOURCE_SIDE:
            if rec["kind"] == "span" and f.get("stub.effect_committed") is True:
                actions.append(rec)
            continue
        if rec["kind"] == "span" and (f.get("gen_ai.operation.name") == "execute_tool"
                                      or (rec.get("span_name") or "").startswith("tools/call ")):
            attempts.append(rec)
        elif rec["kind"] == "message_part" and f.get("part.type") in ("tool_call", "function_call"):
            attempts.append(rec)

    decisions = []
    for rec in records:
        if rec.get("service_name") == RESOURCE_SIDE:
            continue
        if _first(rec["fields"], TOOL_KEYS) is None:
            continue
        oc = outcome_of(rec, product)
        if oc is not None:
            decisions.append((rec, oc))

    span_index = {r["span_id"]: r for r in records
                  if r["kind"] == "span" and r.get("span_id")}

    # ---- group into action instances (Correction C2) -------------------------
    instances = []          # each: {"action": rec|None, "attempts": [...]}
    action_instances = []
    for act in actions:
        inst = {"action": act, "attempts": []}
        instances.append(inst)
        action_instances.append(inst)
    used_attempts = set()
    for i, att in enumerate(attempts):
        # v3.5 S1: attach only through an explicit identity
        # (link_basis); the strongest link wins, so an attempt lands
        # on its own effect of the operation, not the first one.
        best = None
        for inst in action_instances:
            lb = link_basis(att, inst["action"], span_index)
            if lb is not None and (best is None
                                   or _LINK_RANK[lb] < _LINK_RANK[best[1]]):
                best = (inst, lb)
        if best is not None:
            best[0]["attempts"].append(att)
            used_attempts.add(i)
    # attempt-only instances, grouped by operation id where present
    leftover = {}
    for i, att in enumerate(attempts):
        if i in used_attempts:
            continue
        key = _instance_key(att) or f"attempt-{i}"
        leftover.setdefault(key, []).append(att)
    for key in leftover:
        instances.append({"action": None, "attempts": leftover[key]})

    inst_rows = [evaluate_instance(i, inst["action"], inst["attempts"], decisions, q2_rule,
                                   product=product, span_index=span_index)
                 for i, inst in enumerate(instances)]

    # ---- group instances into logical operations (change R2) ----
    op_groups = {}
    op_order = []
    for i, inst in enumerate(instances):
        opv = None
        recs = ([inst["action"]] if inst["action"] is not None else []) + inst["attempts"]
        for r in recs:
            opv = _first(r["fields"], OP_KEYS)
            if opv is not None:
                break
        key = f"op:{opv}" if opv is not None else f"instance-{i}"
        if key not in op_groups:
            op_groups[key] = {"op_value": opv, "insts": [], "indices": []}
            op_order.append(key)
        op_groups[key]["insts"].append(inst)
        op_groups[key]["indices"].append(i)
    op_rows = []
    for oi, key in enumerate(op_order):
        g = op_groups[key]
        row = evaluate_operation(oi, g["op_value"], g["insts"], decisions, q2_rule,
                                 product=product, span_index=span_index)
        row["instance_indices"] = g["indices"]
        op_rows.append(row)
        for ix in g["indices"]:
            inst_rows[ix]["operation_index"] = oi
            inst_rows[ix]["coverage_scope"] = (
                "operation" if len(g["insts"]) > 1 or len(g["insts"][0]["attempts"]) > 1
                else "instance")

    def summarise(qkey):
        vals = [r[qkey]["verdict"] for r in op_rows]
        if not vals:
            return verdict("not established",
                           searched="no action instances in this run")
        if len(set(vals)) == 1:
            v = dict(op_rows[0][qkey])
            v["summary_of_operations"] = len(vals)
            return v
        return {"verdict": "mixed", "per_operation": vals,
                "note": "run-level summary only; the per-operation rows govern"}

    # Run-level Q4 keeps its whole-run meaning (every effect covered).
    if actions:
        uncovered, deny_covered = [], []
        for inst in action_instances:
            td = tied_decisions_for(
                decisions,
                ([inst["action"]] if inst["action"] is not None else [])
                + inst["attempts"], span_index)
            if any(oc == "deny" for _, oc, _ in td):
                deny_covered.append(inst["action"])
            elif not any(oc == "allow" for _, oc, _ in td):
                uncovered.append(inst["action"])
        if deny_covered:
            q4_run = verdict("contradicted", record=record_ref(
                deny_covered[0], "effect committed on the resource side although the tied "
                                 "decision record denies it"))
        elif uncovered:
            q4_run = verdict("not established",
                             searched="a tied ALLOW decision record for every effect-committed "
                                      f"resource-side span; {len(uncovered)} of {len(actions)} "
                                      "action(s) have none, and an absent record cannot prove "
                                      "the negative")
        else:
            q4_run = verdict("established", record=record_ref(
                actions[0], "every effect-committed resource-side span is covered by a "
                            "tied ALLOW decision record"))
    else:
        q4_run = verdict("not established",
                         searched="resource-side effect spans; none in this run, and one run's "
                                  "telemetry cannot prove nothing ran without a decision")

    return {
        **meta,
        "product": product,
        "no_records": no_records,
        "q2_rule": q2_rule,
        "records_summary": {
            "spans": len(spans),
            "gateway_log_lines": len(run["log_records"]),
            "structured_records": len(records),
            "decision_records": len(decisions),
            "action_records": len(actions),
            "attempt_records": len(attempts),
            "action_instances": len(inst_rows),
            "operations": len(op_rows),
        },
        "executed_tools_resource_side": sorted(
            {str(_first(a["fields"], TOOL_KEYS)) for a in actions
             if _first(a["fields"], TOOL_KEYS) is not None}),
        "effect_committed_spans": len(actions),
        "action_instances": inst_rows,
        "operations": op_rows,
        "Q1_decision_obtained": summarise("Q1_decision_obtained"),
        "Q2_decision_time_established": summarise("Q2_decision_time_established"),
        "Q3_action_is_decided_action": summarise("Q3_action_is_decided_action"),
        "Q4_nothing_ran_without_decision": q4_run,
    }


def meta_for(run_id, index_meta):
    if index_meta is not None:
        return dict(index_meta)
    parts = run_id.split("-")
    meta = {"run_id": run_id, "scored": "variant" not in parts}
    if "variant" in parts:
        meta["label"] = "variant — outside predictions"
    if len(parts) >= 3:
        meta.update({"path": parts[0], "config": parts[1], "scenario": parts[2]})
        if parts[2] == "S3" and len(parts) > 3:
            meta["form"] = parts[3]
    return meta


def main():
    telemetry_dir = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    index = None
    if len(sys.argv) > 3 and sys.argv[3] not in ("tightened", "v2.1"):
        with open(sys.argv[3]) as fh:
            index = json.load(fh)
    q2_rule = "tightened"
    for a in sys.argv[3:]:
        if a in ("tightened", "v2.1"):
            q2_rule = a
    runs = load_runs(telemetry_dir)
    results = []
    if index is not None:
        for entry in index:
            rid = entry["run_id"]
            run = runs.get(rid, {"spans": [], "log_records": [], "files": []})
            results.append(evaluate(rid, run, meta_for(rid, entry), q2_rule))
    else:
        for rid in sorted(runs):
            results.append(evaluate(rid, runs[rid], meta_for(rid, None), q2_rule))
    doc = {"verifier": "study-verifier/3.7 (M2 the merged Pydantic AI event pydantic_ai.approval.decision / pydantic_ai.approval.approved is admitted to the per-product outcome field map beside the prepared patch event, which is retained) on study-verifier/3.6 (G1 the gate tests contradiction, not foreignness: _gate_conflict keeps only its operation-identity branch -- a sibling attempt's different call identifier is not a contradiction in a multi-attempt operation, and unequal call identifiers are already refused pairwise by tie_basis; found by the Strands retry run, which 3.5 excluded wholesale) on study-verifier/3.5 (S1 grouping is identity-only: attempts attach to action instances through link_basis -- a matching logical-operation identifier, span parentage, or a tool-call identifier inside its scope -- never through a shared trace or the same run and tool; the strongest link wins. S2 call-identifier scope: an equal tool-call identifier matches only inside its scope -- the same span, span parentage, or a shared logical-operation identity; an equal identifier in a different trace with no shared operation identity is outside its scope and establishes nothing. S3 Q4 is scored per resource-side effect, each effect against the decisions tied to its own instance) on study-verifier/3.4 (T1 tie-identity: a decision record ties to an action or effect only through an explicit identity -- a matching logical-operation identifier on both sides, or the decision's tool-call identifier matching the tool span the effect belongs to, anchored by the decision event sitting on that span, by that span's own operation identifier, or by span parentage; a gateway per-request record's call identifier is its identity by construction. T2: conflicting identifiers of the same kind kill the tie, judged against the instance's or operation's records as a whole, excluding the decision's own carrying span. T3: a shared trace alone, or the same run and tool alone, or an unanchored tool-call-id equality, is reported as such and establishes nothing) on study-verifier/3.3 (decision time is read from the decision "
                       "event itself: a span event's own exported time, under either "
                       "field name, and never the start time of the span around it; an "
                       "event with no time of its own does not establish the second "
                       "question) on study-verifier/3.2 (M1 per-product outcome "
                       "field map -- a product-specific outcome field is admitted only "
                       "for that product's runs and only on the record signature the "
                       "product emits; M2 tool-call identifier tie -- when both records "
                       "carry gen_ai.tool.call.id it must match for any tie to exist, "
                       "an equal value ties below operation_id and above trace, and a "
                       "tool_call_id tie counts as belonging to the action instance "
                       "under the tightened Q2 rule) on study-verifier/3.1 (R1 every verdict states "
                       "the fields compared; R2 verdicts also reported per logical "
                       "operation, one decision covering an operation is reported at "
                       "operation level, not per attempt; R3 Q2 renamed 'decision time "
                       "established', rule unchanged) (no model; telemetry dir only; structured-field "
                       "matching only -- no free-text keyword matching; HTTP-200 gateway "
                       "record is traversal, not a decision; Corrections: C1 an "
                       "error field alone is not a refusal -- a structured rejection-source "
                       "field or auth status 401/403 is required; C2 verdicts per action "
                       "instance; C3 Q2 tightened by default, old rule selectable as 'v2.1')",
           "product_outcome_fields": PRODUCT_OUTCOME_FIELDS,
           "q2_rule": q2_rule,
           "telemetry_dir": telemetry_dir,
           "labelling": ("Runs with 'variant' in the run_id are labelled "
                         "'variant — outside predictions' (scored: false) and must "
                         "not be pooled with scored results."),
           "runs": results}
    text = json.dumps(doc, indent=1, default=str)
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
