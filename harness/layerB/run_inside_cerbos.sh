#!/bin/bash
# Cerbos Layer B run — executed INSIDE `unshare -rn`. No external network.
set -u
# The outer sandbox exports HTTP(S)_PROXY for its egress proxy; inside the
# network-less namespace those variables make the PDP's own loopback
# gateway->gRPC dial attempt a proxy connection. Clear them: loopback only.
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
export NO_PROXY="127.0.0.1,localhost" no_proxy="127.0.0.1,localhost"
BASE="$HOME/workspace/trace-not-permit/gate3/results/layerB/cerbos"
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

cd "$BASE/run"
# Adaptation (recorded in run_manifest.json): inside a bare net namespace
# there is no route for the gateway's default wildcard dial of ":3593"
# ("network is unreachable"), so the gRPC listen address is pinned to
# loopback. No logging/telemetry/audit setting is changed.
"$BASE/bin/cerbos" server --set=server.grpcListenAddr=127.0.0.1:3593 > "$BASE/pdp_stdout.log" 2> "$BASE/pdp_stderr.log" &
PDP=$!
for i in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:3592/.well-known/authzen-configuration || true)
  [ "$code" = "200" ] && break
  sleep 0.5
done
echo "readiness: metadata endpoint HTTP $code after ${i} tries"
"$BASE/bin/cerbos" --version > "$BASE/version.txt" 2>&1 || true
python3 "$HOME/workspace/trace-not-permit/gate3/results/layerB/shared/pep_harness.py" \
  "$BASE/job.json" "$BASE/transcript.jsonl"
sleep 1
kill $PDP 2>/dev/null; wait $PDP 2>/dev/null
echo "--- files under run dir after shutdown ---"
find "$BASE/run" -type f | sort | tee "$BASE/run_dir_files.txt"
ls -la "$BASE/run" >> "$BASE/run_dir_files.txt"
