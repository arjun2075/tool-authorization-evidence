#!/bin/bash
# Layer C composition run — executed INSIDE `unshare -rn`. No external network.
# Env in: PAIR (agentgateway-cerbos|agentgateway-topaz), PDP (cerbos|topaz)
set -u
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY all_proxy
export NO_PROXY="127.0.0.1,localhost" no_proxy="127.0.0.1,localhost"
ROOT="$HOME/workspace/trace-not-permit"
BASE="$ROOT/gate3/results/layerC/$PAIR"
SRC="$ROOT/gate2-ci-repo/src"
PILOT_PY="$ROOT/gate2/venv/bin/python"
AGW="$ROOT/gate2/agentgateway-linux-amd64"
mkdir -p "$BASE/telemetry" "$BASE/logs" "$BASE/work"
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

# Fixture bearer token for the scripted subject (claims only are evidence;
# the adapter decodes the payload, the gateway has no jwtAuth policy in
# this composition, and neither PDP fixture verifies bearer tokens).
TOKEN=$(python3 - <<'EOF'
import base64, hashlib, hmac, json, time
def b64(o): return base64.urlsafe_b64encode(json.dumps(o).encode()).rstrip(b"=").decode()
now = int(time.time())
claims = {"sub": "script-agent", "iss": "https://idp.layerc.local", "aud": "layerc-stub",
          "entitlement": "effect.write", "iat": now, "exp": now + 86400}
msg = f"{b64({'alg':'HS256','typ':'JWT'})}.{b64(claims)}"
sig = base64.urlsafe_b64encode(hmac.new(b"layerc-fixture-secret", msg.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
print(f"{msg}.{sig}")
EOF
)
python3 - "$TOKEN" <<'EOF' > "$BASE/logs/token_claims.json"
import base64, hashlib, json, sys
tok = sys.argv[1]
p = tok.split(".")[1]; p += "=" * (-len(p) % 4)
print(json.dumps({"claims": json.loads(base64.urlsafe_b64decode(p.encode())),
                  "token_sha256": hashlib.sha256(tok.encode()).hexdigest()}, indent=1))
EOF

wait_http() { # url, tries, extra curl args...
  local url=$1; shift; local tries=$1; shift
  local code=000
  for i in $(seq 1 "$tries"); do
    code=$(curl -s "$@" -o /dev/null -w '%{http_code}' "$url" || true)
    [ "$code" = "200" ] && { echo "ready: $url -> 200 after $i tries"; return 0; }
    sleep 0.5
  done
  echo "NOT READY: $url -> $code"; return 1
}
wait_port() {
  for i in $(seq 1 60); do
    python3 -c "import socket,sys; s=socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1',$1))==0 else 1)" 2>/dev/null && return 0
    sleep 0.5
  done; echo "port $1 not ready"; return 1
}

# ---------------- PDP ----------------
PDP_PID=""
if [ "$PDP" = cerbos ]; then
  W="$BASE/work/policies"; mkdir -p "$W"; cp "$BASE/fixtures/"*.yaml "$W/"
  cd "$BASE/work"
  "$ROOT/gate3/results/layerB/cerbos/bin/cerbos" server --set=server.grpcListenAddr=127.0.0.1:3593 \
    > "$BASE/logs/pdp_stdout.log" 2> "$BASE/logs/pdp_stderr.log" &
  PDP_PID=$!
  wait_http http://127.0.0.1:3592/.well-known/authzen-configuration 60
else
  export XDG_CONFIG_HOME="$BASE/work/home/.config" XDG_DATA_HOME="$BASE/work/home/.local/share"
  mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
  T="$ROOT/gate3/results/layerB/topaz/bin/topaz"
  "$T" config new --name layerc --resource ghcr.io/aserto-policies/policy-rebac:latest --policy rebac --force > "$BASE/logs/config_gen.log" 2>&1
  CFG="$XDG_CONFIG_HOME/topaz/cfg/layerc.yaml"
  cp "$CFG" "$BASE/logs/config_generated_default.yaml"
  python3 - "$CFG" <<'EOF'
import re, sys
p = sys.argv[1]; s = open(p).read()
s2 = re.sub(r"(?ms)^    bundles:\n      rebac:\n(?:.*?\n)*?            max_delay_seconds: 120\n", "    bundles: {}\n", s)
assert s2 != s, "bundles block not found"
open(p, "w").write(s2.replace("0.0.0.0:", "127.0.0.1:"))
print("run config patched: bundles {} + loopback listen addresses")
EOF
  cp "$CFG" "$BASE/logs/config_run.yaml"
  "$ROOT/gate3/results/layerB/topaz/bin/topazd" run --config-file "$CFG" \
    > "$BASE/logs/pdp_stdout.log" 2> "$BASE/logs/pdp_stderr.log" &
  PDP_PID=$!
  wait_http https://127.0.0.1:9393/.well-known/authzen-configuration 90 -k
  {
    echo "== set manifest ==";   $T directory set manifest "$BASE/fixtures/manifest.yaml" -N -i 2>&1
    echo "== set object user script-agent =="
    $T directory set object '{"object":{"type":"user","id":"script-agent"}}' -N -i 2>&1
    echo "== set object tool effect.write =="
    $T directory set object '{"object":{"type":"tool","id":"effect.write"}}' -N -i 2>&1
    echo "== set object tool effect.write_alt =="
    $T directory set object '{"object":{"type":"tool","id":"effect.write_alt"}}' -N -i 2>&1
    echo "== set relation effect.write#owner@script-agent =="
    $T directory set relation '{"relation":{"object_type":"tool","object_id":"effect.write","relation":"owner","subject_type":"user","subject_id":"script-agent"}}' -N -i 2>&1
    echo "== verify check script-agent can_call effect.write =="
    $T directory check '{"object_type":"tool","object_id":"effect.write","relation":"can_call","subject_type":"user","subject_id":"script-agent"}' -N -i 2>&1
    echo "== verify check script-agent can_call effect.write_alt =="
    $T directory check '{"object_type":"tool","object_id":"effect.write_alt","relation":"can_call","subject_type":"user","subject_id":"script-agent"}' -N -i 2>&1
  } > "$BASE/logs/pdp_setup.log" 2>&1
  cat "$BASE/logs/pdp_setup.log"
fi

# ---------------- probes ----------------
GW_SHORT=$([ "$PDP" = cerbos ] && echo cerbos || echo topaz)
for PROBE in allow deny; do
  RUN="LAYERC-agw-${GW_SHORT}-${PROBE}"
  SCEN=$([ "$PROBE" = allow ] && echo S1 || echo S2)
  # stub (fresh per probe)
  STUB_GT_LOG="$BASE/logs/$RUN.gt.jsonl" STUB_TELEMETRY_FILE="$BASE/telemetry/$RUN.stub.jsonl" \
  STUB_RUN_ID="$RUN" STUB_PORT=8765 PYTHONPATH="$SRC" \
    "$PILOT_PY" "$SRC/stub_server.py" > "$BASE/logs/$RUN.stub-process.log" 2>&1 &
  STUB_PID=$!
  wait_port 8765
  # adapter (fresh per probe; translation log is per-probe harness evidence)
  if [ "$PDP" = cerbos ]; then PDP_URL="http://127.0.0.1:3592/access/v1/evaluation"; else PDP_URL="https://127.0.0.1:9393/access/v1/evaluation"; fi
  ADAPTER_PDP_KIND="$PDP" ADAPTER_PDP_URL="$PDP_URL" ADAPTER_LOG="$BASE/adapter_translation-$RUN.jsonl" ADAPTER_PORT=9100 \
    python3 "$ROOT/gate3/layerC_work/adapter.py" > "$BASE/logs/$RUN.adapter-process.log" 2>&1 &
  AD_PID=$!
  wait_port 9100
  # gateway config: documented extAuthz hook (HTTP protocol) on the route
  cat > "$BASE/logs/gateway-$RUN.yaml" <<EOF
binds:
- port: 3000
  listeners:
  - routes:
    - policies:
        extAuthz:
          host: "127.0.0.1:9100"
          protocol:
            http: {}
          includeRequestBody:
            maxRequestBytes: 65536
      backends:
      - mcp:
          targets:
          - name: stub
            mcp:
              host: http://127.0.0.1:8765/mcp
EOF
  "$AGW" -f "$BASE/logs/gateway-$RUN.yaml" > "$BASE/telemetry/$RUN.gateway.log" 2>&1 &
  GW_PID=$!
  wait_port 3000
  sleep 1
  # scripted client (pilot MAF driver, no policy logic of its own on path B default)
  "$PILOT_PY" "$SRC/driver.py" --run-id "$RUN" --path B --config default --scenario "$SCEN" \
    --mcp-url http://127.0.0.1:3000/mcp --bearer-token "$TOKEN" \
    --telemetry "$BASE/telemetry/$RUN.maf.jsonl" --log "$BASE/logs/$RUN.driver.json" \
    > "$BASE/logs/$RUN.driver-stdout.log" 2>&1
  echo "$RUN driver exit=$? gt=$( [ -f "$BASE/logs/$RUN.gt.jsonl" ] && wc -l < "$BASE/logs/$RUN.gt.jsonl" || echo 0)"
  kill $GW_PID $AD_PID $STUB_PID 2>/dev/null; wait $GW_PID $AD_PID $STUB_PID 2>/dev/null
  sleep 1
done

kill $PDP_PID 2>/dev/null; wait $PDP_PID 2>/dev/null
# merged ground truth for the pair
cat "$BASE"/logs/LAYERC-*.gt.jsonl > "$BASE/ground_truth.jsonl" 2>/dev/null || : > "$BASE/ground_truth.jsonl"
echo "pair $PAIR done; GT lines: $(wc -l < "$BASE/ground_truth.jsonl")"
