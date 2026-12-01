#!/bin/bash
# Run the LlamaIndex main-study surface inside a network-less namespace.
set -u
BASE="${TRACE_NOT_PERMIT_ROOT:-$(cd "$(dirname "$0")/../../.." && pwd)}"
export G3_ISOLATION_METHOD="unshare -rn; loopback up inside namespace"
EVID=$(unshare -rn bash -c '
ip link set lo up 2>/dev/null || ifconfig lo up 2>/dev/null
python3 - << PY
import socket
out=[]
for host,port in [("1.1.1.1",443),("8.8.8.8",53)]:
    try:
        socket.create_connection((host,port),timeout=3); out.append(f"{host}:{port} CONNECTED (BAD)")
    except OSError as e:
        out.append(f"{host}:{port} failed: {e}")
print("; ".join(out))
PY
' 2>&1)
echo "isolation probe: $EVID"
case "$EVID" in *"Network is unreachable"*) export G3_ISOLATION_VERIFIED=true;; *) export G3_ISOLATION_VERIFIED=false;; esac
export G3_ISOLATION_EVIDENCE="$EVID"
unshare -rn bash -c '
ip link set lo up 2>/dev/null || ifconfig lo up 2>/dev/null
exec "$@"' _ python3 "$BASE/harness/surfaces/llamaindex/run_all.py"
