import ast, importlib.metadata as md, json, os, sys
site = None
for p in sys.path:
    if "site-packages" in p:
        site = p
pkg_root = os.path.join(site, "mcpgateway")
imports = {}
for root, _, files in os.walk(pkg_root):
    for f in files:
        if f.endswith(".py"):
            path = os.path.join(root, f)
            try:
                tree = ast.parse(open(path, errors="replace").read())
            except Exception:
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        imports.setdefault(a.name.split(".")[0], set()).add(os.path.relpath(path, pkg_root))
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    imports.setdefault(node.module.split(".")[0], set()).add(os.path.relpath(path, pkg_root))
dist_map = md.packages_distributions()
stdlib = sys.stdlib_module_names
missing = {}
for mod, files in sorted(imports.items()):
    if mod in stdlib or mod == "mcpgateway":
        continue
    if mod in dist_map:
        continue
    try:
        __import__(mod)
    except Exception as e:
        missing[mod] = {"files": sorted(files)[:6], "error": f"{type(e).__name__}: {e}"}
meta = md.metadata("mcp-contextforge-gateway")
extras = {}
for r in meta.get_all("Requires-Dist") or []:
    if "extra ==" in r:
        ex = r.split("extra ==")[1].strip().strip('"').strip()
        extras.setdefault(ex, []).append(r.split(";")[0].strip())
print(json.dumps({"installed_dists": sorted({d.metadata["Name"] + "==" + d.version for d in md.distributions()}),
                  "missing_imports": missing, "extras": extras}, indent=1))
