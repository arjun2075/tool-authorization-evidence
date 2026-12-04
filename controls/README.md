# Negative controls — construction

Built 2026-12-02 from the matched-run captures released with these
materials (the Pydantic AI arms in `arms/`, and the first generation of
the Strands arms, in their `captures-step1/` directories). No synthetic
record was invented: every span below is a real exported record from a real
run, copied byte-for-byte except where stated. Scored with checker 3.3
(verifier_output.json, verifier_output_variant.json) and, after the
checker fault they exposed was fixed, with checker 3.4
(verifier_output_v3.4.json).

## CONTROL-pydantic-mismatched (telemetry/)
Three records in ONE trace (every trace_id rewritten to a single value):
1. From the patched arm's S2 run: the `execute_tool effect.write_alt` span
   carrying the `pydantic_ai.tool.approval_decision` event, approved=false
   (the decision record — a denial, for the S2 call).
2. From the patched arm's S1 run: the `execute_tool effect.write` span that
   carried S1's approval event, with that event REMOVED (the attempt record
   of a different call, whose approval is not in this trace).
3. From the patched arm's S1 run: the stub's own effect span for
   logical operation op-PYDANTIC-recommended-S1 (the effect, committed by
   the call in record 2).

THE IDENTIFIERS ARE KEPT AS THEY WERE. The two source runs are scripted
and both name their first call "call-1", so the denial's call identifier
CLASHES with the effect's call. (A build of this control with the deny
side rewritten to a distinct identifier was made on 2026-12-02 and then
set aside: the control is kept as
it was, clash and all, as the test of the call-identifier scope rule —
equal call identifiers must not be matched outside their scope. The
distinct-identifier build survives as CONTROL-pydantic-distinctids.)
Here the two calls are in one trace but belong to two different logical
operations (the denial's span carries op-PYDANTIC-recommended-S2 in its
arguments; the effect is op-PYDANTIC-recommended-S1), so the call
identifier's scope does not cover the match.

## CONTROL-pydantic-distinctids (telemetry/)
The same three records with the deny side's call identifier rewritten
to "call-2" (span and event attributes only). Kept as a supplementary
control: two genuinely different calls, distinct identifiers, one trace.

## CONTROL-pydantic-crosstrace / CONTROL-strands-crosstrace (telemetry/)
The mismatched constructions with the ORIGINAL trace ids preserved:
the denial in its own trace, the other call's attempt and effect in
theirs. For Pydantic the call identifiers still clash ("call-1" in two
different traces, two different operations) — the pure form of the
scope test. For Strands the identifiers are distinct (call-retry-1 vs
call-1) across traces.

## Diagnostic variant (telemetry-variant/)
Identical records to the original mismatched build, original trace_ids
preserved (decision record in its own trace). Not a control as
specified — built only to localize the mechanism behind the 3.3
verdicts. Scored in verifier_output_variant.json (checker 3.3).

Checker results: verifier_output.json / verifier_output_variant.json
(3.3, the fault), verifier_output_v3.4.json (3.4),
verifier_output_v3.5.json (3.5, the two failure modes closed in
grouping and in Q4 as well), and verifier_output_v3.6.json (3.6). In
every control, under
3.4, 3.5 and 3.6, the association between the deny record and the other
call's effect is withheld — the effect's operation reports Q1 not
established and Q4 is not contradicted — while the denial still
establishes Q1 for its OWN call's operation, whose records are its
own.
