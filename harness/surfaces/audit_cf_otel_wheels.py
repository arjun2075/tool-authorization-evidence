#!/usr/bin/env python3
"""Hash-audit every wheel in wheels-contextforge-otel/ against the PyPI JSON
API digest for the exact filename (same method as the the pilot study / the main study base
audits). Writes results to the JSON path given as argv[2]."""
import hashlib
import json
import os
import sys
import urllib.request

WHEEL_DIR = sys.argv[1]
OUT = sys.argv[2]


def parse_wheel(fn):
    # name-version-... .whl ; name may contain underscores
    base = fn[:-4]
    parts = base.split("-")
    name = parts[0].replace("_", "-")
    version = parts[1]
    return name, version


def pypi_digest(name, version, filename):
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    req = urllib.request.Request(url, headers={"User-Agent": "gate3-audit"})
    with urllib.request.urlopen(req, timeout=60) as r:
        doc = json.load(r)
    for f in doc.get("urls", []):
        if f["filename"] == filename:
            return f["digests"]["sha256"]
    return None


results = {}
bad = []
for fn in sorted(os.listdir(WHEEL_DIR)):
    if not fn.endswith(".whl"):
        continue
    path = os.path.join(WHEEL_DIR, fn)
    h = hashlib.sha256(open(path, "rb").read()).hexdigest()
    name, version = parse_wheel(fn)
    try:
        expected = pypi_digest(name, version, fn)
    except Exception as e:
        expected = None
        results[fn] = {"sha256": h, "pypi_sha256": None, "match": False,
                       "error": f"{type(e).__name__}: {e}"}
        bad.append(fn)
        continue
    match = (expected == h)
    results[fn] = {"sha256": h, "pypi_sha256": expected, "match": match}
    if not match:
        bad.append(fn)
    print(f"{'OK ' if match else 'BAD'} {fn}", flush=True)

with open(OUT, "w") as fh:
    json.dump(results, fh, indent=1)
print(f"total={len(results)} mismatches={len(bad)} {bad}")
sys.exit(1 if bad else 0)
