# contextforge-cerbos — not composable as shipped

Pair: IBM ContextForge 1.1.0 × Cerbos 0.58.0 (AuthZEN Authorization API).
Verdict under the the study's Layer C rule: **not composable as shipped** —
no composition was built or run for this pair (no telemetry, no ground
truth, no probes are claimed for it).

Reason: ContextForge documents no config-only external-authorization
hook that delegates decisions to an external service endpoint. Its only
route to an external PDP is its plugin framework (native in-process
plugins, or external plugins implemented as remote MCP servers), where
composing means writing a plugin with logic of its own — expressly the
"not composable as shipped" case in the decision. Full documentary
evidence (docs quotes, the installed 1.1.0 package's plugin-framework
contents, and the gateway config reference's plugins_can_override_rbac
wording) is in ../hook_inventory.md, ContextForge section.
