#!/bin/bash
# Topaz Layer B recorded run — executed INSIDE `unshare -rn`. No external network.
set -u
# Clear the outer sandbox's egress-proxy variables (loopback-only namespace).
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
export NO_PROXY="127.0.0.1,localhost" no_proxy="127.0.0.1,localhost"
BASE="$HOME/workspace/trace-not-permit/gate3/results/layerB/topaz"
ip link set lo up
{
  echo "== isolation checks (must FAIL to connect) =="
  python3 - <<'EOF'
import socket
for host, port in [("1.1.1.1", 443), ("8.8.8.8", 53)]:
    s = socket.socket(); s.settimeout(4)
    try:
        s.connect((host, port)); print(f"CONNECT {host}:{port} SUCCEEDED (ISOLATION FAILURE)")
    except Exception as e:
        print(f"CONNECT {host}:{port} FAILED as expected: {type(e).__name__}: {e}")
    finally:
        s.close()
EOF
  ip addr show lo
} > "$BASE/isolation_evidence.txt" 2>&1
cat "$BASE/isolation_evidence.txt"

export XDG_CONFIG_HOME="$BASE/run/home/.config" XDG_DATA_HOME="$BASE/run/home/.local/share"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
# Generate the shipped-default configuration with the topaz CLI itself.
"$BASE/bin/topaz" config new --name layerb --resource ghcr.io/aserto-policies/policy-rebac:latest --policy rebac --force > "$BASE/config_gen.log" 2>&1
CFG="$XDG_CONFIG_HOME/topaz/cfg/layerb.yaml"
cp "$CFG" "$BASE/config_generated_default.yaml"
# Run copy adaptations (recorded in run_manifest.json), policy-source and
# listen-address only; logging and decision-log settings are untouched:
#  (1) the generated config points OPA at a remote OCI bundle on ghcr.io,
#      unreachable and out of scope inside the namespace -> bundles: {}
#      (the AuthZEN surface under inventory is served by the directory
#      service and does not use the OPA bundle);
#  (2) listen addresses 0.0.0.0 -> 127.0.0.1, because the gateways dial the
#      wildcard address for their own gRPC backend, which has no route in
#      a bare namespace (same class of adaptation as the Cerbos run).
python3 - "$CFG" <<'EOF'
import re, sys
p = sys.argv[1]; s = open(p).read()
s2 = re.sub(r"(?ms)^    bundles:\n      rebac:\n(?:.*?\n)*?            max_delay_seconds: 120\n", "    bundles: {}\n", s)
assert s2 != s, "bundles block not found"
s2 = s2.replace("0.0.0.0:", "127.0.0.1:")
open(p, "w").write(s2)
print("run config patched: bundles {} + loopback listen addresses")
EOF
cp "$CFG" "$BASE/config_run.yaml"
"$BASE/bin/topazd" version > "$BASE/version.txt" 2>&1 || true
"$BASE/bin/topazd" run --config-file "$CFG" > "$BASE/pdp_stdout.log" 2> "$BASE/pdp_stderr.log" &
PDP=$!
for i in $(seq 1 60); do
  code=$(curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1:9393/.well-known/authzen-configuration || true)
  [ "$code" = "200" ] && break
  sleep 0.5
done
echo "readiness: metadata endpoint HTTP $code after ${i} tries"

# Fixture setup via Topaz's own CLI (documented operator path), loopback only.
T="$BASE/bin/topaz"
{
  echo "== set manifest =="
  $T directory set manifest "$BASE/manifest.yaml" -N -i 2>&1
  echo "== set object user alice-fixture =="
  $T directory set object '{"object":{"type":"user","id":"alice-fixture"}}' -N -i 2>&1
  echo "== set object user bob-fixture =="
  $T directory set object '{"object":{"type":"user","id":"bob-fixture"}}' -N -i 2>&1
  echo "== set object doc doc-001 =="
  $T directory set object '{"object":{"type":"doc","id":"doc-001"}}' -N -i 2>&1
  echo "== set relation doc-001#owner@alice-fixture =="
  $T directory set relation '{"relation":{"object_type":"doc","object_id":"doc-001","relation":"owner","subject_type":"user","subject_id":"alice-fixture"}}' -N -i 2>&1
  echo "== verify: get object bob-fixture =="
  $T directory get object '{"object":{"type":"user","id":"bob-fixture"}}' -N -i 2>&1
  echo "== verify: directory check alice can_delete doc-001 =="
  $T directory check '{"object_type":"doc","object_id":"doc-001","relation":"can_delete","subject_type":"user","subject_id":"alice-fixture"}' -N -i 2>&1
  echo "== verify: directory check bob can_delete doc-001 =="
  $T directory check '{"object_type":"doc","object_id":"doc-001","relation":"can_delete","subject_type":"user","subject_id":"bob-fixture"}' -N -i 2>&1
} > "$BASE/setup_log.txt" 2>&1
cat "$BASE/setup_log.txt"

python3 "$HOME/workspace/trace-not-permit/gate3/results/layerB/shared/pep_harness.py" \
  "$BASE/job.json" "$BASE/transcript.jsonl"
sleep 1
kill $PDP 2>/dev/null; wait $PDP 2>/dev/null
echo "--- files under run dir after shutdown ---"
find "$BASE/run" -type f | sort | tee "$BASE/run_dir_files.txt"
echo "--- decisions dir ---" >> "$BASE/run_dir_files.txt"
ls -la "$XDG_DATA_HOME/topaz/decisions" >> "$BASE/run_dir_files.txt" 2>&1
cat "$BASE/run_dir_files.txt"
