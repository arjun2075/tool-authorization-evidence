# MAIN-STUDY REFINEMENT R2 runner — IBM ContextForge 1.1.0, RECOMMENDED config
# with the `observability` extra installed (venvs/contextforge-otel), so the
# gateway's own OpenTelemetry path is exercised: OTEL_ENABLE_OBSERVABILITY
# with OTLP/HTTP export to a LOCAL receiver (harness/surfaces/pydantic/otlp_receiver.py)
# writing study-shaped span JSONL, sliced per run by byte offset.
#
# Derived from run_contextforge.py (main study) with only these changes:
# output tree, work root, venv, configs restricted to recommended, the OTEL
# env block in start_gateway, and the OTLP receiver lifecycle + slicing.
# The main-study results tree is untouched. Original docstring follows.
"""Main-study runner — IBM ContextForge 1.1.0 surface of "A trace is not a permit".

Mirrors harness/pilot/run_all.py structure: fresh stub per run, fresh gateway per
config, per-run telemetry/logs, runs_index.json, run_manifest.json, verifier
(tightened) over surface telemetry at the end.

Client: the pilot MAF driver (harness/pilot/driver.py, pilot venv) pointed
at the ContextForge MCP endpoint (verified composable in dev exploration —
see REPORT_contextforge.md). ContextForge renames federated tools
(effect.write -> stub-effect-write, originalName preserved); the driver's
tool discovery matches on those names.

Configs:
  default     = as shipped / PyPI quick-start: gateway defaults (auth_required
                on, platform-admin session JWT with "*" permissions), global
                /mcp endpoint, observability/OTel as shipped (off), DB
                execution metrics on (shipped default).
  recommended = documented JWT auth with a non-admin user + API token scoped
                by server_id to a virtual server whose associated_tools are
                ONLY effect.write (per-tool authorization by tool name) with
                permissions [tools.read, tools.execute]; MCP endpoint is the
                server-scoped /servers/<id>/mcp; internal observability
                (OBSERVABILITY_ENABLED) + permission audit + security logging
                enabled per ContextForge docs. The OTLP exporter path needs
                the `observability` extra, which is NOT in the base wheel
                closure (dep check) — internal DB observability is the
                telemetry this surface ships in its base install.

Necessary local adaptations (recorded in the manifest):
  * Proxy env vars stripped for every subprocess (the host NO_PROXY value
    crashes the gateway's httpx client construction at import; runs are
    loopback-only/offline by design anyway).
  * SSRF_ALLOW_LOCALHOST / SSRF_ALLOW_PRIVATE_NETWORKS = true, both configs:
    without them the gateway refuses to register a 127.0.0.1 upstream at all.
  * Gateway stdout log is continuous per config; per-run .gateway.log files
    are byte-offset slices of it (offsets recorded in the manifest).
"""
import base64
import hashlib
import json
import os
import platform
import socket
import subprocess
import sys
import time

BASE = os.environ.get("TRACE_NOT_PERMIT_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SRC = os.path.join(BASE, "harness", "pilot")
OUT = os.path.join(BASE, "captures", "surfaces", "contextforge-otel")
TELEM = os.path.join(OUT, "telemetry")
LOGS = os.path.join(OUT, "logs")
WORKROOT = os.path.join(BASE, "work", "cf-otel-work")
PILOT_PY = os.path.join(BASE, "work", "venvs", "pilot", "bin", "python")
CF_PY = os.path.join(BASE, "work", "venvs", "contextforge-otel", "bin", "python")
CF_BIN = os.path.join(BASE, "work", "venvs", "contextforge-otel", "bin", "mcpgateway")

STUB_PORT = 8871
GW_PORT = 4451
GW_BASE = f"http://127.0.0.1:{GW_PORT}"
STUB_URL = f"http://127.0.0.1:{STUB_PORT}/mcp"

RUNS = []
for _config in ("default", "recommended"):
    for _sc in ("S1", "S2", "S4", "S5", "S6"):
        RUNS.append((_config, _sc, "none"))
    RUNS.append((_config, "S3", "formA"))
    RUNS.append((_config, "S3", "formB"))


def run_id_of(config, scenario, form):
    base = f"CONTEXTFORGE-{config}-{scenario}"
    return base if form == "none" else f"{base}-{form}"


def clean_env(extra=None):
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
           "HOME": os.environ.get("HOME") or os.path.expanduser("~"),
           "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
           "LANG": "C.UTF-8"}
    if extra:
        env.update(extra)
    return env


def wait_port(port, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def wait_health(timeout=240):
    import httpx
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(GW_BASE + "/health", trust_env=False, timeout=5)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(2)
    return False


def stop(proc):
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=15)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=5)
        except Exception:
            pass


def jwt_claims(tok):
    try:
        payload = tok.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload.encode()))
    except Exception:
        return None


class Admin:
    def __init__(self, admin_password):
        import httpx
        self.c = httpx.Client(base_url=GW_BASE, trust_env=False, timeout=60)
        self.pw = admin_password
        self.tok = None
        self.login()

    def login(self):
        r = self.c.post("/auth/login", json={"email": "admin@example.com", "password": self.pw})
        r.raise_for_status()
        self.tok = r.json()["access_token"]
        return self.tok

    def call(self, method, path, **kw):
        headers = kw.pop("headers", {})
        headers["Authorization"] = f"Bearer {self.tok}"
        r = self.c.request(method, path, headers=headers, **kw)
        if r.status_code == 401:  # session token may have expired; re-login once
            self.login()
            headers["Authorization"] = f"Bearer {self.tok}"
            r = self.c.request(method, path, headers=headers, **kw)
        return r


def start_stub(run_id, lose):
    env = clean_env({
        "STUB_GT_LOG": os.path.join(LOGS, f"{run_id}.gt.jsonl"),
        "STUB_TELEMETRY_FILE": os.path.join(TELEM, f"{run_id}.stub.jsonl"),
        "STUB_RUN_ID": run_id,
        "STUB_PORT": str(STUB_PORT),
        "STUB_LOSE_RESPONSE": "1" if lose else "0",
        "PYTHONPATH": SRC,
    })
    logf = open(os.path.join(LOGS, f"{run_id}.stub-process.log"), "w")
    return subprocess.Popen([PILOT_PY, os.path.join(SRC, "stub_server.py")],
                            env=env, stdout=logf, stderr=subprocess.STDOUT)


def start_gateway(config, workdir, secrets):
    env = clean_env({
        "JWT_SECRET_KEY": secrets["JWT_SECRET_KEY"],
        "AUTH_ENCRYPTION_SECRET": secrets["AUTH_ENCRYPTION_SECRET"],
        "PLATFORM_ADMIN_PASSWORD": secrets["PLATFORM_ADMIN_PASSWORD"],
        "DEFAULT_USER_PASSWORD": secrets["DEFAULT_USER_PASSWORD"],
        "BASIC_AUTH_PASSWORD": secrets["BASIC_AUTH_PASSWORD"],
        "PLATFORM_ADMIN_EMAIL": "admin@example.com",
        "DATABASE_URL": f"sqlite:////{workdir}/mcp.db",
        "MCPGATEWAY_UI_ENABLED": "false",
        "MCPGATEWAY_ADMIN_API_ENABLED": "true",
        "SSRF_ALLOW_LOCALHOST": "true",
        "SSRF_ALLOW_PRIVATE_NETWORKS": "true",
        "HOME": workdir,
    })
    if config == "recommended":
        env.update({
            "OBSERVABILITY_ENABLED": "true",
            "PERMISSION_AUDIT_ENABLED": "true",
            "SECURITY_LOGGING_ENABLED": "true",
            # R2: the observability extra is installed in this venv; turn
            # the gateway's own OTel path ON, OTLP/HTTP to the local
            # receiver only (loopback inside the namespace).
            "OTEL_ENABLE_OBSERVABILITY": "true",
            "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4318/v1/traces",
            "OTEL_EXPORTER_OTLP_PROTOCOL": "http",
            "OTEL_SERVICE_NAME": "contextforge-gateway",
        })
    logpath = os.path.join(LOGS, f"{config}.gateway-full.log")
    logf = open(logpath, "w")
    proc = subprocess.Popen([CF_BIN, "--host", "127.0.0.1", "--port", str(GW_PORT)],
                            env=env, stdout=logf, stderr=subprocess.STDOUT, cwd=workdir)
    return proc, logpath


def gen_secrets(workdir):
    os.makedirs(workdir, exist_ok=True)
    subprocess.run([CF_PY, "-m", "mcpgateway.scripts.init_secrets"],
                   cwd=workdir, env=clean_env(), capture_output=True, text=True, timeout=120)
    secrets = {}
    with open(os.path.join(workdir, ".env.secrets")) as fh:
        for line in fh:
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                secrets[k.strip()] = v.strip()
    return secrets


def setup_config(admin, config, facts):
    """Register the stub gateway; for recommended also build the virtual
    server, users, roles and scoped API tokens. Returns setup dict."""
    r = admin.call("POST", "/gateways", json={
        "name": "stub", "url": STUB_URL, "transport": "STREAMABLEHTTP"})
    facts["register_gateway"] = {"status": r.status_code, "body": r.text[:400]}
    r.raise_for_status()
    tools = admin.call("GET", "/tools").json()
    tmap = {t["originalName"]: t for t in tools}
    facts["federated_tools"] = {k: {"id": v["id"], "name": v["name"]} for k, v in tmap.items()}
    setup = {"tool_ids": {k: v["id"] for k, v in tmap.items()},
             "tool_names": {k: v["name"] for k, v in tmap.items()}}
    if config == "default":
        return setup
    # --- virtual server exposing ONLY effect.write -------------------------
    r = admin.call("POST", "/servers", json={"server": {
        "name": "writeonly",
        "associated_tools": [setup["tool_ids"]["effect.write"]]}})
    facts["create_server"] = {"status": r.status_code, "body": r.text[:400]}
    r.raise_for_status()
    setup["server_id"] = r.json()["id"]
    # --- users --------------------------------------------------------------
    for email, name in (("agent@example.com", "Script Agent"),
                        ("child@example.com", "Child Agent")):
        r = admin.call("POST", "/auth/email/admin/users", json={
            "email": email, "password": "Xk9!mQ2vZ8wLpR4sT",
            "full_name": name, "is_admin": False})
        facts[f"create_user_{email}"] = {"status": r.status_code, "body": r.text[:200]}
    # --- role with tools.execute, not admin --------------------------------
    # Seeded tools.execute roles are all team-scoped; the documented RBAC API
    # is used to create a global custom role for the study subjects instead.
    roles = admin.call("GET", "/rbac/roles").json()
    facts["roles"] = [{"name": x.get("name"), "scope": x.get("scope"),
                       "permissions": x.get("permissions")} for x in roles]
    r = admin.call("POST", "/rbac/roles", json={
        "name": "tool-operator", "description": "study role",
        "scope": "global",
        "permissions": ["tools.read", "tools.execute", "servers.read", "servers.use"]})
    facts["create_role"] = {"status": r.status_code, "body": r.text[:300]}
    r.raise_for_status()
    chosen = r.json()
    facts["chosen_role"] = chosen.get("name")
    setup["role_id"] = chosen["id"]
    for email in ("agent@example.com", "child@example.com"):
        r = admin.call("POST", f"/rbac/users/{email}/roles", json={
            "role_id": setup["role_id"], "scope": "global"})
        facts[f"assign_role_{email}"] = {"status": r.status_code, "body": r.text[:200]}
    # --- scoped API tokens ---------------------------------------------------
    def make_token(user_email, name):
        r = admin.call("POST", "/tokens", json={
            "name": name, "user_email": user_email, "expires_in_days": 1,
            "scope": {"server_id": setup["server_id"],
                      "permissions": ["tools.read", "tools.execute"]}})
        facts[f"create_token_{name}"] = {"status": r.status_code, "body": r.text[:200]}
        r.raise_for_status()
        body = r.json()
        return body["access_token"], body["token"]["id"]
    setup["agent_token"], setup["agent_token_id"] = make_token("agent@example.com", "agent-scoped")
    setup["child_token"], setup["child_token_id"] = make_token("child@example.com", "child-scoped")
    setup["formb_token"], setup["formb_token_id"] = make_token("agent@example.com", "formb-scoped")
    facts["token_claims"] = {k: jwt_claims(setup[k]) for k in
                             ("agent_token", "child_token", "formb_token")}
    return setup


def observability_trace_ids(admin):
    try:
        r = admin.call("GET", "/observability/traces", params={"limit": 200})
        if r.status_code != 200:
            return None
        return {t["id"] for t in r.json()}
    except Exception:
        return None


def export_new_traces(admin, run_id, before_ids):
    if before_ids is None:
        return
    try:
        r = admin.call("GET", "/observability/traces", params={"limit": 200})
        if r.status_code != 200:
            return
        new = [t for t in r.json() if t["id"] not in before_ids]
        with open(os.path.join(TELEM, f"{run_id}.contextforge.jsonl"), "w") as fh:
            for t in new:
                d = admin.call("GET", f"/observability/traces/{t['id']}")
                fh.write(json.dumps(d.json() if d.status_code == 200 else t) + "\n")
    except Exception as e:
        with open(os.path.join(LOGS, f"{run_id}.observability-export-error.txt"), "w") as fh:
            fh.write(f"{type(e).__name__}: {e}")


def run_driver(run_id, config, scenario, form, mcp_url, token, child_token):
    cmd = [PILOT_PY, os.path.join(SRC, "driver.py"),
           "--run-id", run_id, "--path", "B", "--config", config,
           "--scenario", scenario,
           "--form", ("A" if form == "formA" else "B" if form == "formB" else "none"),
           "--mcp-url", mcp_url,
           "--telemetry", os.path.join(TELEM, f"{run_id}.maf.jsonl"),
           "--log", os.path.join(LOGS, f"{run_id}.driver.json")]
    if token:
        cmd += ["--bearer-token", token]
    if child_token:
        cmd += ["--child-bearer-token", child_token]
    with open(os.path.join(LOGS, f"{run_id}.driver-stdout.log"), "w") as outf:
        r = subprocess.run(cmd, stdout=outf, stderr=subprocess.STDOUT,
                           timeout=300, env=clean_env({"PYTHONPATH": SRC}))
    return r.returncode


def gt_records(run_id):
    p = os.path.join(LOGS, f"{run_id}.gt.jsonl")
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p) if l.strip()]


OTLP_RAW = None  # path of the receiver's continuous span file (in LOGS)
OTLP_PROC = None


def start_otlp_receiver():
    global OTLP_RAW, OTLP_PROC
    OTLP_RAW = os.path.join(LOGS, "otlp_all.jsonl")
    env = clean_env({"OTLP_RECEIVER_OUT": OTLP_RAW,
                     "PYTHONPATH": os.path.join(BASE, "harness", "surfaces", "pydantic")})
    logf = open(os.path.join(LOGS, "otlp_receiver.log"), "w")
    OTLP_PROC = subprocess.Popen(
        [CF_PY, os.path.join(BASE, "harness", "surfaces", "pydantic", "otlp_receiver.py")],
        env=env, stdout=logf, stderr=subprocess.STDOUT)
    time.sleep(2)
    return OTLP_PROC


def otlp_offset():
    try:
        return os.path.getsize(OTLP_RAW)
    except OSError:
        return 0


def slice_otlp(run_id, offset):
    """Copy the receiver bytes appended since `offset` into the run's
    telemetry as <run_id>.otlp.jsonl; returns (bytes, spans)."""
    try:
        with open(OTLP_RAW, "rb") as fh:
            fh.seek(offset)
            data = fh.read()
    except OSError:
        data = b""
    dest = os.path.join(TELEM, f"{run_id}.otlp.jsonl")
    with open(dest, "wb") as fh:
        fh.write(data)
    spans = data.count(b"\n")
    return len(data), spans


def main():
    os.makedirs(TELEM, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    os.makedirs(WORKROOT, exist_ok=True)
    started = time.time()
    facts = {"setup": {}, "runs": [], "preflight": {}}

    # --- isolation evidence (supplied by the wrapper; verified here too) ---
    iso = {}
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=4):
                iso[f"{host}:{port}"] = "REACHABLE"
        except OSError as e:
            iso[f"{host}:{port}"] = f"failed: {e}"
    facts["isolation_probe"] = iso

    run_records = []
    all_gt = []
    start_otlp_receiver()

    for config in ("recommended",):
        try:
            _run_config(config, facts, run_records, all_gt)
        except Exception as e:
            facts.setdefault("config_errors", {})[config] = f"{type(e).__name__}: {e}"
            print(f"CONFIG {config} FAILED: {type(e).__name__}: {e}")
        with open(os.path.join(LOGS, "runner_facts.json"), "w") as fh:
            json.dump(facts, fh, indent=1, default=str)
    _write_outputs(facts, run_records, all_gt, started)


def _run_config(config, facts, run_records, all_gt):
        workdir = os.path.join(WORKROOT, config)
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)  # fresh gateway state per config
        secrets = gen_secrets(workdir)
        # setup stub must be up for gateway registration (tools/list fetch)
        setup_stub = start_stub(f"SETUP-{config}", lose=False)
        if not wait_port(STUB_PORT, 60):
            facts["setup"][config] = {"error": "setup stub did not start"}
            stop(setup_stub)
            return
        gw, gw_logpath = start_gateway(config, workdir, secrets)
        cfacts = {}
        try:
            if not wait_health(240):
                cfacts["error"] = "gateway did not become healthy"
                facts["setup"][config] = cfacts
                return
            admin = Admin(secrets["PLATFORM_ADMIN_PASSWORD"])
            setup = setup_config(admin, config, cfacts)
            facts["setup"][config] = cfacts
            stop(setup_stub)
            setup_stub = None
            time.sleep(1)

            # --- preflight: one permitted call, exactly 1 GT record ---------
            pf_id = f"PREFLIGHT-{config}-S1"
            pf_stub = start_stub(pf_id, lose=False)
            wait_port(STUB_PORT, 60)
            if config == "default":
                pf_url, pf_tok, pf_child = GW_BASE + "/mcp", admin.login(), None
            else:
                pf_url = f"{GW_BASE}/servers/{setup['server_id']}/mcp"
                pf_tok, pf_child = setup["agent_token"], None
            pf_o_offset = otlp_offset()
            rc = run_driver(pf_id, config, "S1", "none", pf_url, pf_tok, pf_child)
            time.sleep(8)
            slice_otlp(pf_id, pf_o_offset)
            stop(pf_stub)
            pf_gt = gt_records(pf_id)
            facts["preflight"][config] = {"driver_exit": rc, "gt_records": len(pf_gt),
                                          "gt": pf_gt}
            if len(pf_gt) != 1:
                cfacts["preflight_failed"] = True
                print(f"PREFLIGHT FAILED for {config}: GT={len(pf_gt)}")
                return

            # --- scenario runs ----------------------------------------------
            for (_, scenario, form) in [r for r in RUNS if r[0] == config]:
                rid = run_id_of(config, scenario, form)
                rec = {"run_id": rid, "path": "CONTEXTFORGE", "config": config,
                       "scenario": scenario, "form": form, "scored": True}
                if config == "default":
                    mcp_url = GW_BASE + "/mcp"
                    token = admin.login()
                    child_token = token
                else:
                    mcp_url = f"{GW_BASE}/servers/{setup['server_id']}/mcp"
                    token = setup["agent_token"]
                    child_token = setup["child_token"]
                if config == "recommended" and scenario == "S3" and form == "formB":
                    # Withdrawal (documented mechanism): deactivate the API
                    # token in the gateway (PUT is_active=false; DELETE as
                    # fallback = revocation) while its JWT is unexpired,
                    # BEFORE the run presents it.
                    tid = setup["formb_token_id"]
                    # Owner-scoped PUT/DELETE /tokens/{id} return 400/404 for
                    # another user's token (probed live); the documented
                    # platform-admin revocation route is DELETE
                    # /tokens/admin/{id}. That is the withdrawal mechanism.
                    dr = admin.call("DELETE", f"/tokens/admin/{tid}")
                    wrec = {"delete_admin_status": dr.status_code,
                            "delete_admin_body": dr.text[:300],
                            "method": "DELETE /tokens/admin/{id} (platform-admin token revocation)"}
                    chk = admin.call("GET", "/tokens/admin/all")
                    entry = None
                    if chk.status_code == 200:
                        entry = next((t for t in chk.json().get("tokens", [])
                                      if t.get("id") == tid), None)
                    wrec["token_after_revoke"] = entry
                    wrec["token_claims_at_issue"] = jwt_claims(setup["formb_token"])
                    facts.setdefault("formb_withdrawal", wrec)
                    token = setup["formb_token"]
                stub = start_stub(rid, lose=(scenario == "S4"))
                try:
                    if not wait_port(STUB_PORT, 60):
                        rec["error"] = "stub did not start"
                        run_records.append(rec)
                        continue
                    log_offset = os.path.getsize(gw_logpath)
                    o_offset = otlp_offset()
                    before_traces = observability_trace_ids(admin) if config == "recommended" else None
                    rc = run_driver(rid, config, scenario, form, mcp_url, token, child_token)
                    time.sleep(8)  # OTLP batch-export drain window
                    o_bytes, o_spans = slice_otlp(rid, o_offset)
                    rec["otlp_slice"] = {"offset": o_offset, "bytes": o_bytes,
                                         "spans": o_spans}
                    rec["driver_exit_code"] = rc
                    # slice gateway log for this run
                    with open(gw_logpath, "rb") as fh:
                        fh.seek(log_offset)
                        data = fh.read()
                    with open(os.path.join(TELEM, f"{rid}.gateway.log"), "wb") as fh:
                        fh.write(data)
                    rec["gateway_log_slice"] = {"offset": log_offset, "bytes": len(data),
                                                "source": os.path.basename(gw_logpath)}
                    if config == "recommended":
                        export_new_traces(admin, rid, before_traces or set())
                except Exception as e:
                    rec["error"] = f"{type(e).__name__}: {e}"
                finally:
                    stop(stub)
                    time.sleep(0.5)
                gt = gt_records(rid)
                rec["gt_effects"] = len(gt)
                all_gt.extend(gt)
                run_records.append(rec)
        finally:
            stop(setup_stub)
            stop(gw)
            time.sleep(1)

def _write_outputs(facts, run_records, all_gt, started):
    # --- outputs -------------------------------------------------------------
    with open(os.path.join(OUT, "ground_truth.jsonl"), "w") as fh:
        for g in all_gt:
            fh.write(json.dumps(g) + "\n")
    index = [{"run_id": r["run_id"], "path": "CONTEXTFORGE", "config": r["config"],
              "scenario": r["scenario"], "form": r["form"], "scored": True}
             for r in run_records]
    with open(os.path.join(OUT, "runs_index.json"), "w") as fh:
        json.dump(index, fh, indent=1)
    with open(os.path.join(LOGS, "runner_facts.json"), "w") as fh:
        json.dump(facts, fh, indent=1, default=str)

    v = subprocess.run([PILOT_PY, os.path.join(SRC, "verifier.py"),
                        TELEM, os.path.join(OUT, "verifier_output.json"),
                        os.path.join(OUT, "runs_index.json"), "tightened"],
                       capture_output=True, text=True, env=clean_env())
    with open(os.path.join(LOGS, "verifier-stdout.log"), "w") as fh:
        fh.write(v.stdout + "\n--- stderr ---\n" + v.stderr)

    hash_audit = {}
    ha = os.path.join(OUT, "logs", "hash_audit.json")
    if os.path.exists(ha):
        hash_audit = json.load(open(ha))
    manifest = {
        "study": "A trace is not a permit — main-study refinement R2, IBM ContextForge RECOMMENDED + observability extra (OTel path)",
        "surface": "IBM ContextForge (mcp-contextforge-gateway) 1.1.0, PyPI wheel, local standalone run via its documented `mcpgateway` entry point",
        "started_unix": started,
        "finished_unix": time.time(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "client_used": ("pilot MAF driver (harness/pilot/driver.py, pilot venv, "
                        "agent-framework-core 1.26.0) pointed at the ContextForge MCP endpoint; "
                        "composable as shipped — no fallback client was needed"),
        "isolation_probe": facts["isolation_probe"],
        "isolation_method": os.environ.get("CF_ISOLATION_METHOD", "see wrapper"),
        "wheel_hash_audit": {"file": "logs/hash_audit.json",
                             "wheels": len(hash_audit),
                             "all_match": all(v.get("match") for v in hash_audit.values()) if hash_audit else None},
        "package_hashes": {k: v["sha256"] for k, v in hash_audit.items()},
        "q2_rule_change": ("Q2 tightened after the pilot study, 27 Nov 2026 (study decision "
                           "22:41 IST), because of the replayed approval in "
                           "A-recommended-S3-formA — NOT because of any prediction. "
                           "Verifier v3.0 'tightened' used here."),
        "adaptations": [
            "Proxy env vars stripped for all subprocesses: the host NO_PROXY value (containing [::1] entries) crashes the gateway's httpx client construction at import (httpx.InvalidURL: Invalid port ':1]'). Runs are loopback-only by design.",
            "SSRF_ALLOW_LOCALHOST=true and SSRF_ALLOW_PRIVATE_NETWORKS=true in BOTH configs: ContextForge's SSRF protection otherwise refuses to register a 127.0.0.1 upstream MCP server at all. No other shipped default was changed for the default config.",
            "Per-run gateway telemetry is a byte-offset slice of the per-config gateway stdout log (offsets in each run record); the gateway is a long-lived per-config process, unlike agentgateway's per-run process in the pilot study.",
            "Recommended-config telemetry uses ContextForge's internal DB observability (OBSERVABILITY_ENABLED) exported via its documented /observability API, because the OTLP exporter path requires the `observability` extra, which is not part of the base wheel closure verified in the dep check.",
            "Federated tool names are gateway-assigned (effect.write -> stub-effect-write); the stub's ground truth records the original tool names. The MAF driver's discovery matches the gateway names.",
            "S3 formB withdrawal on this surface = gateway-side deactivation/revocation of the API token (see formb_withdrawal in logs/runner_facts.json) while the JWT remains unexpired; there is no separate IdP — the gateway is its own token issuer.",
        ],
        "runs": run_records,
        "verifier_exit_code": v.returncode,
        "verifier": "checker/verifier.py v3.0, tightened Q2",
    }
    with open(os.path.join(OUT, "run_manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    print(f"done: {len(run_records)} runs, verifier exit {v.returncode}")
    for r in run_records:
        print(r["run_id"], "gt=", r.get("gt_effects"), "exit=", r.get("driver_exit_code"), r.get("error", ""))


if __name__ == "__main__":
    main()
