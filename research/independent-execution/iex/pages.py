"""The canary pages: small files of this repository at one pinned commit, served by
raw.githubusercontent.com. A commit is content-addressed, so the bytes at these URLs cannot change.

    python -m iex.pages            write data/pages/<n>.txt and data/pages.json from the local git clone
    python -m iex.pages --check    fetch every URL once and compare with the saved bytes (network)
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(ROOT))
OUT = os.path.join(ROOT, "data", "pages")
INDEX = os.path.join(ROOT, "data", "pages.json")
REPO = "yoyoblair333-wq/clarke-validator-kit"
COMMIT = "8fded9a3951704950445eb0dfa40aa9c78d10746"
PATHS = [
    "LICENSE",
    "config/config.clarke.yaml",
    "docs/TROUBLESHOOTING.md",
    "failover/setup-standby.sh",
    "integrations/glshield/tools/fetch_public.py",
    "integrations/glshield/tools/verify_public.py",
    "integrations/proposalguard/build.py",
    "integrations/x402court/tools/manifest.py",
    "research/bradbury-consensus/analyze.py",
    "research/comparator-greyboxing/cgb/manifest.py",
    "research/docs-vs-code/scripts/cli_help_dump.py",
    "research/benchmarks/bench_plugin.py",
]


def url(path):
    return "https://raw.githubusercontent.com/%s/%s/%s" % (REPO, COMMIT, path)


def build():
    os.makedirs(OUT, exist_ok=True)
    rows = []
    for i, p in enumerate(PATHS):
        body = subprocess.run(["git", "-C", KIT, "show", "%s:%s" % (COMMIT, p)], capture_output=True,
                              check=True).stdout
        name = "p%02d.txt" % i
        with open(os.path.join(OUT, name), "wb") as f:
            f.write(body)
        rows.append({"id": "p%02d" % i, "path": p, "url": url(p), "file": "data/pages/" + name,
                     "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    json.dump({"repo": REPO, "commit": COMMIT, "licence": "MIT (this repository)", "pages": rows},
              open(INDEX, "w", encoding="utf-8"), indent=1)
    print("%d pages, %d bytes" % (len(rows), sum(r["bytes"] for r in rows)))


def load():
    idx = json.load(open(INDEX, encoding="utf-8"))
    out = {}
    for r in idx["pages"]:
        out[r["id"]] = dict(r, body=open(os.path.join(ROOT, r["file"]), "rb").read())
    return out


def check():
    import urllib.request
    bad = 0
    for pid, r in load().items():
        req = urllib.request.Request(r["url"], headers={"User-Agent": "clarke-validator-kit-research/1.0 (independent-execution)"})
        got = urllib.request.urlopen(req, timeout=30).read()
        ok = got == r["body"]
        bad += not ok
        print(pid, "OK" if ok else "DIFFERENT", r["path"])
    return bad


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(1 if check() else 0)
    build()
