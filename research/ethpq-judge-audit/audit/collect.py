"""Collect every public ethpq submission, verdict and policy, pinned by SHA-256.

Read-only. Hosts: ethpq.org, raw.githubusercontent.com, api.github.com (and, via
rpc_read.mjs, studio.genlayer.com). At most one request every 2.6 s per host
(< 25/min), custom User-Agent. Every response body is stored gzip-compressed
(mtime 0, so bytes are deterministic) under data/raw/http/<sha256>.gz and listed
in data/raw/fetch_log.json with its URL, status, size and SHA-256 of the
*uncompressed* bytes.
"""
import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

HERE = Path(__file__).resolve().parent.parent
RAW = HERE / "data" / "raw"
UA = "ethpq-judge-audit/1.0 (read-only research audit; clarke-validator-kit)"
GAP = 2.6
TRACKS = ["post-quantum-signatures", "keccak-proving", "verified-ethereum", "pq-evm-blueprints"]
OWNER = "MuncleUscles"
CA = os.environ.get("REQUESTS_CA_BUNDLE") or ("/root/.ccr/ca-bundle.crt" if Path("/root/.ccr/ca-bundle.crt").exists() else True)

_last = {}


def _wait(host):
    t = _last.get(host, 0) + GAP - time.time()
    if t > 0:
        time.sleep(t)
    _last[host] = time.time()


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def store(body: bytes) -> str:
    h = sha256(body)
    p = RAW / "http" / (h + ".gz")
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as f:
            with gzip.GzipFile(fileobj=f, mode="wb", mtime=0, compresslevel=9, filename="") as g:
                g.write(body)
    return h


class Fetcher:
    def __init__(self):
        self.log = []
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA

    def get(self, url, tries=4, accept=None):
        host = urlparse(url).netloc
        for i in range(tries):
            _wait(host)
            try:
                hdr = {"Accept": accept} if accept else {}
                r = self.s.get(url, timeout=60, verify=CA, headers=hdr)
            except requests.RequestException as e:
                print("retry", url, e, file=sys.stderr)
                time.sleep(5 * (i + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(10 * (i + 1))
                continue
            body = r.content
            h = store(body) if r.status_code == 200 else None
            self.log.append({"url": url, "status": r.status_code, "bytes": len(body), "sha256": h,
                             "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
            return r.status_code, body
        self.log.append({"url": url, "status": None, "bytes": 0, "sha256": None,
                         "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        return None, b""


def collect_http():
    f = Fetcher()
    # ethpq.org itself is not reachable from the collection host (egress policy);
    # its text is pinned from its generator, scripts/initiative-pages.mjs (collect_sources).
    for t in TRACKS:
        st, body = f.get(f"https://raw.githubusercontent.com/{OWNER}/{t}/evidence/index.json")
        for name in ["open-policy.json", "open-deployment.json", "open.json"]:
            f.get(f"https://raw.githubusercontent.com/{OWNER}/{t}/main/.open-math/{name}")
        if st == 200:
            idx = json.loads(body)
            for e in idx.get("entries", []):
                if e.get("report"):
                    f.get(f"https://raw.githubusercontent.com/{OWNER}/{t}/evidence/{e['report']}")
        # pull requests (unauthenticated API, 1-2 pages per track)
        for page in range(1, 4):
            st, body = f.get(f"https://api.github.com/repos/{OWNER}/{t}/pulls?state=all&per_page=100&page={page}",
                             accept="application/vnd.github+json")
            if st != 200 or len(json.loads(body)) < 100:
                break
    return f.log


def collect_sources():
    """Judge contract source at each deployed protocol commit, from a local pnp.fun clone (read-only)."""
    repo = os.environ.get("PNP_REPO", "/tmp/pnp-ve/pnp-client")
    out = []
    commits = ["7957c63a0d4ee6e88755c153c8b19348236ccf14", "5c34c5d6d50e8e4da0932cbbf3d692315ea662f7",
               "a2a28236abd2f4f91cd637333a4c75b36e625b31", "20d4440eff75def39d638b2137382fc80233df3e"]
    for c in commits:
        body = subprocess.run(["git", "-C", repo, "show", f"{c}:contracts/research_v5.py"], capture_output=True, check=True).stdout
        blob = subprocess.run(["git", "-C", repo, "rev-parse", f"{c}:contracts/research_v5.py"], capture_output=True, text=True, check=True).stdout.strip()
        out.append({"url": f"https://github.com/{OWNER}/pnp.fun/blob/{c}/contracts/research_v5.py", "commit": c,
                    "git_blob": blob, "status": 200, "bytes": len(body), "sha256": store(body)})
    page_commit = "e48e360c59536e557e36bd38bb22077cc2b20d60"
    body = subprocess.run(["git", "-C", repo, "show", f"{page_commit}:scripts/initiative-pages.mjs"], capture_output=True, check=True).stdout
    blob = subprocess.run(["git", "-C", repo, "rev-parse", f"{page_commit}:scripts/initiative-pages.mjs"], capture_output=True, text=True, check=True).stdout.strip()
    out.append({"url": f"https://github.com/{OWNER}/pnp.fun/blob/{page_commit}/scripts/initiative-pages.mjs", "commit": page_commit,
                "git_blob": blob, "status": 200, "bytes": len(body), "sha256": store(body)})
    return out


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or ["sources", "http"]
    logp = RAW / "fetch_log.json"
    log = json.loads(logp.read_text()) if logp.exists() else {}
    if "sources" in which:
        log["sources"] = collect_sources()
    if "http" in which:
        log["http"] = collect_http()
    log["user_agent"] = UA
    logp.write_text(json.dumps(log, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
