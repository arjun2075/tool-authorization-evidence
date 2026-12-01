# Layer C — hook inventory evidence (all four gateway × PDP pairs)

Collected 27 Nov 2026. Network use was doc reading via search/fetch only;
all runs were local inside `unshare -rn`.

## agentgateway v1.7.0 — DOCUMENTED external-authorization hook: YES

Source: agentgateway documentation, "External authorization"
(https://docs.solo.io/agentgateway/standalone/latest/documentation/configuration/security/authorization/external-authz/,
page updated 2026-11-24, fetched 2026-11-27). Verbatim quotes:

> "When authorization decisions need to be made out-of-process, use an
> external authorization policy. This policy has agentgateway send the
> request to an external server, such as Open Policy Agent which decides
> whether the request is allowed or denied. You can configure agentgateway
> to do this by using the External Authorization gRPC service or by using
> HTTP requests."

> "The Envoy External Authorization gRPC service provides a standardized
> API to make authorization decisions. Agentgateway is API-compatible
> with the Envoy External Authorization gRPC service."

> "HTTP External Authorization allows sending plain HTTP requests to an
> authorization service. If the service returns a 2xx status code, the
> request is allowed. Otherwise, it is denied."

> "`includeRequestHeaders` — Specific headers to include in the
> authorization request. If unset, the gRPC protocol sends all request
> headers. The HTTP protocol sends only 'Authorization'."
> "`includeRequestBody.maxRequestBytes` — Maximum size of request body to
> buffer (default: 8192)"

Corroboration from the pinned binary itself
(`gate2/agentgateway-linux-amd64`, sha256
`1b2fc01a2de29ca113bbb6258b5cae7b1eb3c724071c09d687a449132f2f42f8`,
`--version` → 1.7.0): its embedded config schema defines `ExtAuthz`
(one of `service` / `host` / `backend` targets; `protocol` one of `grpc`
/ `http`; `failureMode` default `deny`; `includeRequestHeaders`;
`includeRequestBody` with `maxRequestBytes` default 8192) and
`ExtAuthzProtocol.http` (path/redirect/body CEL, includeResponseHeaders,
addRequestHeaders, metadata). The exact gateway configuration used here
(routing-based `binds/listeners/routes` form with `policies.extAuthz`)
was accepted by this binary's `--validate-only` ("Configuration is
valid!") before any run; the per-probe configs as run are preserved in
each pair's `logs/gateway-<run>.yaml`.

Independent corroboration that this hook is used exactly this way —
a translation adapter between it and a PDP's native API — is the
PingAuthorize integration write-up (developer.pingidentity.com,
"Centralizing MCP Authorization with PingAuthorize — Part 2:
agentgateway"): "The gateway can delegate authorization decisions via
Envoy's external authorization filter — a gRPC `Authorization/Check`
call… a small standalone translation adapter that speaks Envoy ext_authz
on one side and the PingAuthorize Sideband API on the other"; "The
adapter is a separate process, not a plugin inside the gateway binary.
The agentgateway's `extAuthz` policy simply points at it over gRPC."

**Consequence:** agentgateway × Cerbos and agentgateway × Topaz are
composable as shipped via this hook. This study used the **HTTP**
protocol variant (documented above; the gRPC variant needs a gRPC stack
that is not in the audited pilot venv — `import grpc` fails there — and
the decision requires only a documented hook, not a specific protocol).

## IBM ContextForge 1.1.0 — NO config-only external-authorization hook

What exists is a **plugin framework**: authorization-relevant hooks
(`tool_pre_invoke`, `http_auth_check_permission`, `http_auth_resolve_user`,
…) are points where a *plugin* — a component someone writes and deploys —
executes. Evidence:

1. Plugin Framework Specification (ibm.github.io/mcp-context-forge,
   "Plugin Framework Specification — ContextForge AI Gateway", v1.0):
   the framework "provides a comprehensive, production-ready system for
   extending ContextForge functionality through pluggable middleware
   components"; plugin types are "**native plugins** (running
   in-process)" and "**External Plugins** (Remote MCP Servers) —
   Standalone MCP servers implementing plugin logic… Communicate via MCP
   protocol… Examples: OPA filter, Cedar Policy Plugin (RBAC),
   LlamaGuard". In both types the integrating party supplies the plugin
   implementation; there is no configuration field anywhere in the spec
   that names an external authorization *endpoint* for the gateway to
   delegate decisions to.
2. The installed 1.1.0 base package (the audited install in
   `gate3/venvs/contextforge`) ships only the framework machinery under
   `mcpgateway/plugins/` (`gateway_plugin_manager.py`, `policy.py`,
   `metadata.py`, `violation_codes.py`, …) — no plugin implementations —
   plus `cpex` scaffolding/templates for *authoring* plugins. The
   gateway's own config reference ties authorization short-circuiting to
   plugins, verbatim (`mcpgateway/config.py`):
   "`plugins_can_override_rbac`: Allow HTTP_AUTH_CHECK_PERMISSION
   plugins to short-circuit built-in RBAC grants. Disabled by default…"
   — i.e. even the permission-check hook is a plugin slot, not an
   endpoint delegation.
3. The Correction ContextForge surface report (`gate3/REPORT_contextforge.md`
   §2, §4, F-CF-1) already established on this same audited install: "in
   the base install, no documented authorization control evaluates
   tool-call arguments; argument-aware controls exist only via the
   `plugins` extra (cpex-* plugin packages), which is outside the audited
   base closure". The OPA/Cedar plugins named in the spec are separate
   plugin packages a deployer installs and configures — and in any case
   they speak OPA/Cedar, not the AuthZEN Authorization API of the two
   PDPs in this study; reaching Cerbos/Topaz from them would still
   require writing plugin logic of one's own.

**Consequence (initial design decision):** composing ContextForge with either PDP
would require writing a plugin with logic of its own → both ContextForge
pairs are **"not composable as shipped"**. They were NOT built. See
`contextforge-cerbos/` and `contextforge-topaz/` for the per-pair
records.
