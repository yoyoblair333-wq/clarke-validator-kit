#!/usr/bin/env python3
"""Leak scan: no private key, classical or post-quantum, may appear in this folder.

Checks every file against (1) the exact value of every key in ~/.config/glkit/keys.json (all roles,
with and without 0x), (2) every TEST-ONLY secret derived from this folder's demo master: the
classical secp256k1 keys of all agents, claimants and the sender, and the LMS seeds of every demo
PQ key, (3) PEM private-key blocks and `private_key = 0x<64 hex>` assignments. Prints only file names
and a short reason, never a value. Exit 1 on a hit."""
import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SKIP_DIRS = {"__pycache__", ".pytest_cache"}
KEYS = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
ASSIGN = re.compile(r"(?i)(private[_ ]?key|secret[_ ]?key|mnemonic_phrase)\s*[:=]\s*[\"']?(0x)?[0-9a-f]{64}\b")
SECP_LABELS = ["agent%d" % i for i in range(1, 7)] + ["holder2-claimant", "forger-claimant", "tx-sender"] + \
    ["fu-agent%d" % i for i in range(31, 37)]
LMS_LABELS = ["agent1-k1", "agent1-k2", "agent2-k1", "agent3-k1", "agent5-k1", "agent6-k1", "agent6-k2", "attacker4-k1",
              "forger2-k1", "forger2-k2", "forger2-k3"] + ["fu-agent%d-k1" % i for i in range(31, 37)]


def secrets():
    out = {}
    if os.path.exists(KEYS):
        for role, v in json.load(open(KEYS)).items():
            out[str(v).lower().removeprefix("0x")] = "glkit key (%s)" % role
    try:
        from pqagent import keys as K
        m = K.master(create=False)
        for i, v in enumerate(K.all_secret_values(m, SECP_LABELS, LMS_LABELS)):
            out[v.lower()] = "derived demo secret #%d" % i
    except KeyError:
        pass
    return out


def scan(root=ROOT):
    sec = secrets()
    hits = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or set(p.relative_to(root).parts) & SKIP_DIRS:
            continue
        try:
            t = p.read_text(errors="ignore").lower()
        except Exception:
            continue
        for v, what in sec.items():
            if v and len(v) >= 32 and v in t:
                hits.append((str(p.relative_to(root)), what))
        if re.search(r"-----begin (?:ec |rsa )?private key-----", t):
            hits.append((str(p.relative_to(root)), "PEM private key"))
        if ASSIGN.search(t):
            hits.append((str(p.relative_to(root)), "private-key assignment"))
    return hits, len(sec)


if __name__ == "__main__":
    hits, n = scan()
    for f, why in hits:
        print("LEAK", f, why)
    print("leak scan: %d hit(s); checked %d known secret values" % (len(hits), n))
    sys.exit(1 if hits else 0)
