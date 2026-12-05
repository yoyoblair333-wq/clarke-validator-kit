"""Record the exact source lines cited in RESULTS.md, with each file's sha256 at the pinned commit.

Usage: python3 scripts/cite_sources.py <pnp.fun checkout at d071197> <dir-with-track-clones>
"""
import hashlib
import json
import os
import subprocess
import sys

PNP = "d0711977159006d59dc622f1a256c79339d7f727"
CITES = [
    # (id, repo, path, first line, last line)
    ("R1a", "pnp.fun", "github/runtime.mjs", 25, 40),
    ("R1e", "pnp.fun", "github/runtime.mjs", 100, 117),
    ("R1b", "pnp.fun", "github/research-recovery.mjs", 23, 35),
    ("R1c", "pnp.fun", "github/open-worker.mjs", 764, 764),
    ("R1d", "pnp.fun", "github/batch-studio-client.mjs", 24, 28),
    ("R2a", "pnp.fun", "github/open-worker.mjs", 639, 654),
    ("R2b", "pnp.fun", "src/note-cap.mjs", 57, 67),
    ("R2c", "pnp.fun", "github/open-worker.mjs", 217, 217),
    ("R2d", "pnp.fun", "github/open-worker.mjs", 633, 637),
    ("R3e", "pnp.fun", "github/journaled-transaction.mjs", 29, 29),
    ("R1f", "pnp.fun", "github/batch-studio-client.mjs", 49, 62),
    ("R3a", "pnp.fun", "github/journaled-transaction.mjs", 12, 12),
    ("R3b", "pnp.fun", "github/journaled-transaction.mjs", 117, 149),
    ("R3c", "pnp.fun", "src/studio-client.mjs", 48, 62),
    ("R3d", "pnp.fun", "github/research-recovery.mjs", 15, 16),
    ("R4a", "pnp.fun", "github/claim-recovery.mjs", 19, 19),
    ("R4b", "pnp.fun", "github/open-select.mjs", 262, 266),
    ("R4c", "pnp.fun", "github/open-select.mjs", 291, 303),
    ("R5a", "pnp.fun", "github/studio-history.mjs", 24, 44),
    ("R5b", "pnp.fun", "github/journaled-transaction.mjs", 94, 98),
    ("R6a", "pnp.fun", "github/open-worker.mjs", 600, 604),
    ("R6b", "pnp.fun", "github/open-worker.mjs", 704, 707),
    ("R7a", "pnp.fun", "github/claim-recovery.mjs", 22, 31),
    ("R7b", "pnp.fun", "github/open-select.mjs", 141, 142),
    ("W1", "post-quantum-signatures", ".github/workflows/research.yml", 16, 34),
    ("W2", "post-quantum-signatures", ".github/workflows/recover-research.yml", 1, 32),
    ("W3", "post-quantum-signatures", ".github/workflows/preflight.yml", 17, 25),
]


def main(pnp, tracks):
    out = []
    for cid, repo, path, a, b in CITES:
        if repo == "pnp.fun":
            data = subprocess.run(["git", "-C", pnp, "show", f"{PNP}:{path}"], check=True, capture_output=True).stdout
            commit = PNP
        else:
            r = os.path.join(tracks, repo)
            commit = subprocess.run(["git", "-C", r, "rev-parse", "origin/main"], check=True, capture_output=True, text=True).stdout.strip()
            data = subprocess.run(["git", "-C", r, "show", f"{commit}:{path}"], check=True, capture_output=True).stdout
        lines = data.decode().split("\n")
        excerpt = "\n".join(lines[a - 1:b])
        out.append({"id": cid, "repo": "MuncleUscles/" + repo, "commit": commit, "path": path, "lines": [a, b],
                    "file_sha256": hashlib.sha256(data).hexdigest(), "excerpt": excerpt[:4000],
                    "excerpt_sha256": hashlib.sha256(excerpt.encode()).hexdigest()})
    json.dump(out, open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "source_citations.json"), "w"), indent=1)
    for c in out:
        print(c["id"], c["path"], c["lines"], c["excerpt"].split("\n")[0][:90])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
