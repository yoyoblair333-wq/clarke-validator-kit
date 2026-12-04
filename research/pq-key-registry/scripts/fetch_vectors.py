"""Extract the NIST ACVP test vectors this study uses into data/vectors/ (gzip JSON).

Source: github.com/usnistgov/ACVP-Server, gen-val/json-files/*/internalProjection.json at the
pinned commit below. Fetched with a sparse, blob-filtered git clone (no other network use).

    python3 scripts/fetch_vectors.py [WORKDIR]       (default WORKDIR /tmp/pqreg/vec)
"""
import gzip
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "data", "vectors")
REPO = "https://github.com/usnistgov/ACVP-Server"
COMMIT = "c719d09ba78c58c8a2083f0967c23fafb2e088bc"
SETS = {
    "LMS-sigVer-SP800-208": lambda g: True,
    "LMS-sigVer-1.0": lambda g: True,
    "LMS-keyGen-1.0": lambda g: True,
    "ML-DSA-sigVer-FIPS204": lambda g: g.get("preHash") != "preHash" and not g.get("externalMu"),
    "SLH-DSA-sigVer-FIPS205": lambda g: g.get("preHash") != "preHash" and g["parameterSet"] in (
        "SLH-DSA-SHA2-128s", "SLH-DSA-SHAKE-128s", "SLH-DSA-SHA2-128f"),
}


def main(work):
    src = os.path.join(work, "acvp")
    if not os.path.isdir(src):
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout", REPO, src], check=True)
    subprocess.run(["git", "-C", src, "sparse-checkout", "set", "--no-cone"]
                   + ["/gen-val/json-files/%s/internalProjection.json" % s for s in SETS], check=True)
    subprocess.run(["git", "-C", src, "checkout", "-q", COMMIT], check=True)
    os.makedirs(OUT, exist_ok=True)
    index = {"source": REPO, "commit": COMMIT, "files": {}}
    for name, keep in SETS.items():
        path = os.path.join(src, "gen-val", "json-files", name, "internalProjection.json")
        raw = open(path, "rb").read()
        d = json.loads(raw)
        d["testGroups"] = [g for g in d["testGroups"] if keep(g)]
        for g in d["testGroups"]:          # signing keys are not needed to test verification
            for t in g["tests"]:
                t.pop("sk", None)
        n = sum(len(g["tests"]) for g in d["testGroups"])
        out = os.path.join(OUT, name + ".json.gz")
        with gzip.GzipFile(out, "wb", mtime=0) as f:
            f.write(json.dumps(d, sort_keys=True).encode())
        index["files"][name] = {"upstream_sha256": hashlib.sha256(raw).hexdigest(), "groups": len(d["testGroups"]),
                                "tests": n}
        print(name, len(d["testGroups"]), "groups", n, "tests")
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pqreg/vec")
