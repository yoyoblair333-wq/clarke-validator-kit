#!/usr/bin/env python3
"""Fetch the published licence metadata of the frozen package list (stdlib only).

npm:       https://registry.npmjs.org/<name>/latest           -> "license"
PyPI:      https://pypi.org/pypi/<name>/json                   -> info.license, info.license_expression,
                                                                  "License ::" classifiers, info.version
crates.io: https://crates.io/api/v1/crates/<name>              -> crate.max_version, versions[0].license

Raw responses are written gzipped to <out_dir>/raw/, a summary to <out_dir>/registry.json.
A 404 is recorded as "not published", not as an error.

Usage: python3 -I registry.py <prereg.json> <out_dir>
"""
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.request

UA = "licence-map-research/1.0 (stdlib urllib)"
URL = {
    "npm": "https://registry.npmjs.org/{}/latest",
    "pypi": "https://pypi.org/pypi/{}/json",
    "crates": "https://crates.io/api/v1/crates/{}",
}


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main(prereg, out_dir):
    spec = json.load(open(prereg))
    os.makedirs(os.path.join(out_dir, "raw"), exist_ok=True)
    summary = []
    for p in spec["packages"]:
        url = URL[p["registry"]].format(p["name"])
        status, body = fetch(url)
        fn = f"{p['registry']}__{p['name']}.json.gz"
        with gzip.GzipFile(os.path.join(out_dir, "raw", fn), "wb", mtime=0) as fh:
            fh.write(body)
        rec = {**p, "url": url, "http_status": status, "raw": "raw/" + fn,
               "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if status == 200:
            d = json.loads(body)
            if p["registry"] == "npm":
                rec.update(version=d.get("version"), license=d.get("license"))
            elif p["registry"] == "pypi":
                info = d["info"]
                rec.update(version=info.get("version"), license=info.get("license"),
                           license_expression=info.get("license_expression"),
                           classifiers=[c for c in info.get("classifiers", []) if c.startswith("License ::")])
            else:
                mv = d["crate"].get("max_version")
                v0 = next((v for v in d.get("versions", []) if v.get("num") == mv), (d.get("versions") or [{}])[0])
                rec.update(version=mv, license=v0.get("license"),
                           licenses_all_versions=sorted({str(v.get("license")) for v in d.get("versions", [])}))
        summary.append(rec)
        print(p["registry"], p["name"], status, rec.get("version"), rec.get("license"), rec.get("license_expression"), rec.get("classifiers"))
        time.sleep(1)
    json.dump(summary, open(os.path.join(out_dir, "registry.json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
