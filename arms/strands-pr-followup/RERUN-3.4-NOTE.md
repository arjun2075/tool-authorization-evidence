Rerun 2026-12-02 for checker 3.4. Same upstream
commit (0ad3bd71f9682bfeacc25c6fe41bea48a9c2fff7), same harness, same
configuration, same exporter as the first run in ARM_MANIFEST.json,
with two changes in the harness copy used for these arms: (1) the file
exporter now writes each span event's own time under both "timestamp"
and "time_unix_nano" (it already wrote "timestamp"); (2) the harness's
checker copy is now 3.4 (3.3 kept beside it). The first run's captures
are preserved in captures-step1/; this run's captures are in captures/.
Isolation verified inside the namespace (see rerun34.log). Verdicts
under checker 3.4 are identical to the first run's captures at every level.
