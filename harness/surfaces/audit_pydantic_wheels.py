"""Audit every downloaded wheel's sha256 against the PyPI JSON API digest
for the exact filename, BEFORE install. Mismatch -> nonzero exit, no install."""
import hashlib
import json
import os
import re
import sys
import urllib.request

WHEELS = sys.argv[1]
OUT = sys.argv[2]

def parse(fn):
    # name-version-...whl ; name may contain underscores
    m = re.match(r"^(.+)-([0-9][^-]*)-", fn)
    return m.group(1).replace("_", "-"), m.group(2)

results = []
ok = True
for fn in sorted(os.listdir(WHEELS)):
    if not fn.endswith(".whl"):
        continue
    path = os.path.join(WHEELS, fn)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    name, version = parse(fn)
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    with urllib.request.urlopen(url, timeout=60) as r:
        meta = json.load(r)
    expected = None
    for f in meta.get("urls", []):
        if f["filename"] == fn:
            expected = f["digests"]["sha256"]
            break
    match = expected == digest
    if not match:
        ok = False
    results.append({"file": fn, "package": name, "version": version,
                    "sha256": digest, "pypi_digest": expected, "match": match})
    print(f"{'OK ' if match else 'MISMATCH'} {fn} {digest[:16]}...")
with open(OUT, "w") as fh:
    json.dump({"all_match": ok, "count": len(results), "wheels": results}, fh, indent=1)
print(f"total {len(results)} all_match={ok}")
sys.exit(0 if ok else 1)
