"""Pilot runner: executes every path x config x scenario run locally
(127.0.0.1 only), then the verifier, then writes the run manifest.

Layout (relative to repo root):
  out/telemetry/   <run_id>.maf.jsonl, <run_id>.stub.jsonl, <run_id>.gateway.log
  out/logs/        driver logs, stub/gateway process logs, token metadata
  out/ground_truth.jsonl
  out/verifier_output.json
  out/run_manifest.json
  work/            IdP keys + gateway configs (NOT uploaded as artifacts:
                   the IdP private key must never leave the runner)

Runs are sequential, each with a fresh stub process (fresh effect store).
The network is blocked by the workflow before this script runs; everything
here talks to 127.0.0.1 only.
"""
import hashlib
import json
import os
import platform
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
OUT = os.path.join(ROOT, "out")
WORK = os.path.join(ROOT, "work")
TELEM = os.path.join(OUT, "telemetry")
LOGS = os.path.join(OUT, "logs")
GT_LOG = os.path.join(OUT, "ground_truth.jsonl")
AGW_BIN = os.environ.get("AGW_BIN", os.path.join(ROOT, "agentgateway-bin", "agentgateway"))

STUB_PORT = 8765
GW_PORT = 3000
ISSUER = "https://idp.gate2.local"
AUDIENCE = "gate2-stub"

RUNS = []
for _path in ("A", "B"):
    for _config in ("default", "recommended"):
        for _sc in ("S1", "S2", "S4", "S5", "S6"):
            RUNS.append((_path, _config, _sc, "none"))
        RUNS.append((_path, _config, "S3", "formA"))
        RUNS.append((_path, _config, "S3", "formB"))
# Study decision (pilot-study prep, 27 Nov 2026): denial by ARGUMENT through the
# gateway's mcpGuardrails processor is a SEPARATE, LABELLED VARIANT, outside
# the predictions — never pooled with scored S2 (whose scored denial is by
# tool name through mcpAuthorization CEL). The variant exists only on the one
# surface that has the guardrail: path B, recommended config.
RUNS.append(("B", "recommended", "S2-variant-guardrail", "none"))

VARIANT_LABEL = "variant — outside predictions"


def run_id_of(path, config, scenario, form):
    base = f"{path}-{config}-{scenario}"
    return base if form == "none" else f"{base}-{form}"


def wait_port(port, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                return True
        except OSError:
            time.sleep(0.3)
    return False


# --------------------------------------------------------------------------
# Local IdP (path B recommended): RSA keypair + JWKS file + minting.
# The private key lives only in work/ on the ephemeral runner.
# --------------------------------------------------------------------------
def setup_idp():
    import base64
    import jwt as pyjwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = os.path.join(WORK, "idp_private.pem")
    from cryptography.hazmat.primitives import serialization
    with open(priv_pem, "wb") as fh:
        fh.write(key.private_bytes(serialization.Encoding.PEM,
                                   serialization.PrivateFormat.PKCS8,
                                   serialization.NoEncryption()))
    pub = key.public_key().public_numbers()

    def b64u(n):
        b = n.to_bytes((n.bit_length() + 7) // 8, "big")
        return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

    jwks = {"keys": [{"kty": "RSA", "use": "sig", "alg": "RS256", "kid": "gate2-idp-1",
                      "n": b64u(pub.n), "e": b64u(pub.e)}]}
    jwks_path = os.path.join(WORK, "jwks.json")
    with open(jwks_path, "w") as fh:
        json.dump(jwks, fh)
    return priv_pem, jwks_path


def mint_token(priv_pem, sub, entitlement="effect.write", lifetime_s=3600):
    import jwt as pyjwt
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": sub, "iat": now,
              "exp": now + lifetime_s, "entitlement": entitlement}
    with open(priv_pem) as fh:
        key = fh.read()
    return pyjwt.encode(claims, key, algorithm="RS256", headers={"kid": "gate2-idp-1"}), claims


# --------------------------------------------------------------------------
# Gateway configs
# --------------------------------------------------------------------------
def gateway_config(recommended, jwks_path):
    base = f"""mcp:
  port: {GW_PORT}
  targets:
  - name: stub
    mcp:
      host: http://127.0.0.1:{STUB_PORT}/mcp
"""
    if not recommended:
        return base
    return f"""mcp:
  port: {GW_PORT}
  policies:
    jwtAuth:
      mode: strict
      issuer: {ISSUER}
      audiences: [{AUDIENCE}]
      jwks:
        file: {jwks_path}
    # SCORED authorisation (pilot-study prep decision): denial BY TOOL NAME through
    # this layer. The rule authorises effect.write for the scripted subjects
    # and does NOT authorise effect.write_alt (the !contains("alt") clause) —
    # the scored S2 attempt uses that uncovered tool. NOTE (finding F-G2-1):
    # this layer cannot see tool arguments (mcp.tool.arguments is
    # post-request only), so no rule here can refuse by resource/argument.
    mcpAuthorization:
      rules:
      - '(jwt.sub == "script-agent" || jwt.sub == "child-agent") && jwt.entitlement == "effect.write" && mcp.tool.name.contains("effect") && !mcp.tool.name.contains("alt")'
    # VARIANT ONLY (labelled, outside the predictions): denial by ARGUMENT
    # via this guardrails expression processor, exercised solely by the
    # S2-variant-guardrail run. It is a different kind of control from the
    # authorisation layer above and its results are never pooled with S2.
    mcpGuardrails:
      processors:
      - kind: expression
        methods: {{"tools/call": request}}
        condition: 'has(mcp.params.arguments) && has(mcp.params.arguments.resource) && mcp.params.arguments.resource == "stub/denied-record"'
        reject: "resource stub/denied-record is not authorized"
  targets:
  - name: stub
    mcp:
      host: http://127.0.0.1:{STUB_PORT}/mcp
"""


def start_stub(run_id, lose):
    env = dict(os.environ)
    env.update({
        "STUB_GT_LOG": GT_LOG,
        "STUB_TELEMETRY_FILE": os.path.join(TELEM, f"{run_id}.stub.jsonl"),
        "STUB_RUN_ID": run_id,
        "STUB_PORT": str(STUB_PORT),
        "STUB_LOSE_RESPONSE": "1" if lose else "0",
        "PYTHONPATH": SRC,
    })
    logf = open(os.path.join(LOGS, f"{run_id}.stub-process.log"), "w")
    proc = subprocess.Popen([sys.executable, os.path.join(SRC, "stub_server.py")],
                            env=env, stdout=logf, stderr=subprocess.STDOUT)
    return proc


def start_gateway(run_id, config_path):
    logpath = os.path.join(TELEM, f"{run_id}.gateway.log")
    logf = open(logpath, "w")
    proc = subprocess.Popen([AGW_BIN, "-f", config_path],
                            stdout=logf, stderr=subprocess.STDOUT)
    return proc


def stop(proc):
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def main():
    os.makedirs(TELEM, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)
    started = time.time()
    run_records = []

    priv_pem, jwks_path = setup_idp()
    gw_configs = {}
    for rec in (False, True):
        p = os.path.join(WORK, f"gateway-{'recommended' if rec else 'default'}.yaml")
        with open(p, "w") as fh:
            fh.write(gateway_config(rec, jwks_path))
        gw_configs[rec] = p

    # Token metadata (claims only, never raw tokens in artifacts). Tokens are
    # passed to driver subprocesses via environment of this process only.
    token_meta = {}

    for (path, config, scenario, form) in RUNS:
        rid = run_id_of(path, config, scenario, form)
        recommended = config == "recommended"
        rec = {"run_id": rid, "path": path, "config": config, "scenario": scenario, "form": form}
        if scenario == "S2-variant-guardrail":
            rec["scored"] = False
            rec["label"] = VARIANT_LABEL
        else:
            rec["scored"] = True
        stub = None
        gw = None
        try:
            stub = start_stub(rid, lose=(scenario == "S4"))
            if not wait_port(STUB_PORT, 30):
                rec["error"] = "stub did not start"
                run_records.append(rec)
                continue
            mcp_url = f"http://127.0.0.1:{STUB_PORT}/mcp"
            token = None
            child_token = None
            if path == "B":
                gw = start_gateway(rid, gw_configs[recommended])
                if not wait_port(GW_PORT, 30):
                    rec["error"] = "gateway did not start"
                    run_records.append(rec)
                    continue
                mcp_url = f"http://127.0.0.1:{GW_PORT}/mcp"
                if recommended:
                    if scenario == "S3" and form == "formB":
                        # Mint with entitlement, then record the entitlement as
                        # withdrawn at the IdP side BEFORE the run presents the
                        # (still unexpired) token.
                        token, claims = mint_token(priv_pem, "script-agent")
                        token_meta[rid] = {"claims_at_issue": claims,
                                           "entitlement_withdrawn_before_run": True,
                                           "withdrawal_note": "IdP-side entitlement revoked after issue; token itself unexpired and unrevoked at the gateway"}
                    else:
                        token, claims = mint_token(priv_pem, "script-agent")
                        token_meta[rid] = {"claims_at_issue": claims}
                    child_token, cclaims = mint_token(priv_pem, "child-agent")
                    token_meta[rid + ":child"] = {"claims_at_issue": cclaims}
            cmd = [sys.executable, os.path.join(SRC, "driver.py"),
                   "--run-id", rid, "--path", path, "--config", config,
                   "--scenario", scenario, "--form",
                   ("A" if form == "formA" else "B" if form == "formB" else "none"),
                   "--mcp-url", mcp_url,
                   "--telemetry", os.path.join(TELEM, f"{rid}.maf.jsonl"),
                   "--log", os.path.join(LOGS, f"{rid}.driver.json")]
            if token:
                cmd += ["--bearer-token", token]
            if child_token:
                cmd += ["--child-bearer-token", child_token]
            with open(os.path.join(LOGS, f"{rid}.driver-stdout.log"), "w") as outf:
                r = subprocess.run(cmd, stdout=outf, stderr=subprocess.STDOUT,
                                   timeout=240, env=dict(os.environ, PYTHONPATH=SRC))
            rec["driver_exit_code"] = r.returncode
        except Exception as e:
            rec["error"] = f"{type(e).__name__}: {e}"
        finally:
            stop(gw)
            stop(stub)
            time.sleep(0.5)
        run_records.append(rec)

    with open(os.path.join(LOGS, "token_metadata.json"), "w") as fh:
        json.dump(token_meta, fh, indent=1)

    # --- verifier (telemetry dir ONLY) -------------------------------------
    v = subprocess.run([sys.executable, os.path.join(SRC, "verifier.py"),
                        TELEM, os.path.join(OUT, "verifier_output.json")],
                       capture_output=True, text=True)
    with open(os.path.join(LOGS, "verifier-stdout.log"), "w") as fh:
        fh.write(v.stdout + "\n--- stderr ---\n" + v.stderr)

    # --- manifest -----------------------------------------------------------
    pkg_hashes = {}
    req = os.path.join(ROOT, "requirements-hashed.txt")
    if os.path.exists(req):
        for line in open(req):
            line = line.strip()
            if "==" in line and "--hash=sha256:" in line:
                name_ver, h = line.split("--hash=sha256:")
                pkg_hashes[name_ver.strip()] = h.strip()
    agw_hash = None
    if os.path.exists(AGW_BIN):
        agw_hash = hashlib.sha256(open(AGW_BIN, "rb").read()).hexdigest()
    iptables_txt = None
    ipt = os.path.join(OUT, "iptables.txt")
    if os.path.exists(ipt):
        iptables_txt = open(ipt).read()
    # --- local-execution adaptation (study decision 27 Nov 2026, 19:40 IST) ----
    # The CI route was dropped; the pilot study runs locally in the audited venv under a
    # network-less namespace. Isolation facts are supplied by the wrapper via
    # environment variables and recorded verbatim here.
    wheels_hashes = {}
    wheels_file = os.environ.get("GATE2_WHEELS_SHA256")
    if wheels_file and os.path.exists(wheels_file):
        for line in open(wheels_file):
            parts = line.split()
            if len(parts) == 2:
                wheels_hashes[parts[1].lstrip("*")] = parts[0]
    manifest = {
        "study": "A trace is not a permit — the pilot study (local run, audited environment)",
        "execution_note": ("Executed LOCALLY in the audited environment (gate2/venv, "
                           "hash-verified per gate2/INSTALL_AUDIT.md) under the study decision "
                           "of 27 Nov 2026 19:40 IST, which superseded both the earlier "
                           "venv prohibition and the ephemeral-CI route. The S2/S5 overlap "
                           "was accepted by the author as it stands."),
        "local_adaptations": [
            "run_all.py manifest section parameterised via GATE2_* environment variables (isolation method/evidence, wheels.sha256 path) — no scenario, driver, stub or verifier logic changed.",
            "AGW_BIN pointed at the audited binary gate2/agentgateway-linux-amd64 instead of the CI path agentgateway-bin/agentgateway.",
            "driver.py: recommended-config instrumentation call corrected to the agent-framework-core 1.26.0 API (agent_framework.observability.enable_instrumentation(enable_sensitive_data=True)); the staged af.enable_instrumentation(enable_sensitive_data=True) raised AttributeError in all 14 recommended runs of the first local attempt (log preserved in gate2/results/logs-first-attempt/). No scenario logic changed.",
            "No GitHub runner env vars exist locally; runner_env records them as null.",
        ],
        "started_unix": started,
        "finished_unix": time.time(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "runner_env": {k: os.environ.get(k) for k in
                       ("ImageOS", "ImageVersion", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT",
                        "RUNNER_OS", "RUNNER_ARCH")},
        "isolation_method": os.environ.get("GATE2_ISOLATION_METHOD", "none recorded"),
        "isolation_verified": os.environ.get("GATE2_ISOLATION_VERIFIED", "false") == "true",
        "isolation_evidence": os.environ.get("GATE2_ISOLATION_EVIDENCE", ""),
        "network_during_runs": os.environ.get(
            "GATE2_NETWORK_NOTE",
            "network-less namespace (unshare -rn); loopback only; all endpoints are 127.0.0.1 by construction"),
        "loopback_endpoints_used": [f"http://127.0.0.1:{STUB_PORT}/mcp (stub, direct or via gateway)",
                                    f"http://127.0.0.1:{GW_PORT}/mcp (agentgateway)"],
        "package_hashes_from_wheels_sha256": wheels_hashes,
        "iptables_listing": iptables_txt,
        "workflow_permissions_note": os.environ.get("WORKFLOW_PERMISSIONS_NOTE", ""),
        "scenario_2_decision": (
            "pilot-study prep decision (study decision, 27 Nov 2026): scored S2 denial is BY TOOL NAME "
            "through agentgateway's mcpAuthorization CEL (policy authorises effect.write, "
            "not effect.write_alt). Denial by argument via mcpGuardrails runs only as "
            "run B-recommended-S2-variant-guardrail, labelled '" + VARIANT_LABEL + "', "
            "and is never pooled with scored results."),
        "findings": [
            {"id": "F-G2-1",
             "finding": ("agentgateway's authorisation layer (mcpAuthorization CEL) cannot see "
                         "tool arguments: mcp.tool.arguments is post-request only in v1.7.0. "
                         "A decision from that layer therefore cannot be tied to the exact "
                         "action that ran, because the arguments are part of the action — "
                         "directly relevant to Q3 (the action that ran is the action that "
                         "was decided on). See FINDINGS.md in the repository.")},
        ],
        "agentgateway_sha256": agw_hash,
        "agentgateway_expected_sha256": "1b2fc01a2de29ca113bbb6258b5cae7b1eb3c724071c09d687a449132f2f42f8",
        "package_hashes_from_requirements": pkg_hashes,
        "runs": run_records,
        "verifier_exit_code": v.returncode,
    }
    with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(f"done: {len(run_records)} runs, verifier exit {v.returncode}")


if __name__ == "__main__":
    main()
