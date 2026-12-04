"""One command: regenerate every number in the README from the raw data, two ways, and check them.

    python3 reproduce.py            offline; no network
    python3 reproduce.py --tests    also run the 54+ offline pytest tests

Raw data (hashed in data/RAW_SHA256SUMS): data/live/run.json, data/live/transactions.jsonl.gz,
data/live/reads.json, data/live/demo_keys_public.json, data/vectors/*.
Derivation A: scripts/analyze.py (uses the pqreg package)          -> data/summary.json
Derivation B: verify.py (independent libraries, no pqreg import)   -> data/crosscheck_verify.json
Derivation C: scripts/crosscheck_offline.py (re-executes every recorded transaction offline against the
              same contract and compares with the studionet chain reads) -> data/crosscheck_offline.json
The headline table compares them and the control pairs; exit 0 only if everything agrees.
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
RAW = ["data/live/run.json", "data/live/transactions.jsonl.gz", "data/live/reads.json",
       "data/live/demo_keys_public.json"] + sorted(
    os.path.join("data/vectors", f) for f in os.listdir(os.path.join(ROOT, "data", "vectors")))

# control pairs: same key / same bytes / same action, one variable changed; the effect must appear
# only in the second member of each pair.
CONTROLS = [
    ("S10_v2_reregister_slh", "A07_tampered_slh", "same SLH-DSA key: intact proof vs one flipped byte"),
    ("S01_v1_register_lms_m32", "A01_replay_exact", "same bytes: first submission vs byte-for-byte resend"),
    ("S06_v3_rotate_mldsa_to_lms_no_old", "A12_locked_rotate_no_old", "rotation without the old key: before vs after lock-in"),
    ("S05_v1_rotate_lms_to_mldsa", "A10_index_reuse", "LMS old-key co-signature: fresh leaf vs already-used leaf"),
    ("S12_v1_rotate_locked", "A13_retired_key_signs", "after lock-in: co-signed by current key vs retired key"),
]


def sh(args):
    print("$", " ".join(args), flush=True)
    return subprocess.run([PY] + args, cwd=ROOT).returncode


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()


NEEDED = ("pytest", "eth_account", "eth_keys", "eth_hash", "dilithium_py", "slhdsa", "pyhsslms")


def bootstrap():
    """Use this interpreter if it has every pinned dependency; otherwise build ./.venv from requirements.txt
    (PyPI only) and re-run this script inside it. Nothing outside this folder is read or written."""
    import importlib.util
    if all(importlib.util.find_spec(m) for m in NEEDED):
        return
    venv = os.path.join(ROOT, ".venv")
    vpy = os.path.join(venv, "bin", "python")
    if os.path.abspath(sys.executable) == os.path.abspath(vpy):
        sys.exit("dependencies still missing inside .venv: " + ", ".join(m for m in NEEDED if not importlib.util.find_spec(m)))
    if not os.path.exists(vpy):
        print("missing dependencies; creating ./.venv from requirements.txt", flush=True)
        subprocess.run([sys.executable, "-m", "venv", venv], check=True)
    subprocess.run([vpy, "-m", "pip", "install", "-q", "-r", os.path.join(ROOT, "requirements.txt")], check=True)
    os.execv(vpy, [vpy, os.path.abspath(__file__)] + sys.argv[1:])


def main():
    bootstrap()
    rc = 0
    with open(os.path.join(ROOT, "data", "RAW_SHA256SUMS"), "w") as f:
        for p in RAW:
            f.write("%s  %s\n" % (sha(p), p))
    if "--tests" in sys.argv:
        rc |= sh(["-m", "pytest"])
    rc |= sh(["scripts/analyze.py"])
    rc |= sh(["scripts/crosscheck_offline.py"])
    sh(["verify.py"])                                   # first pass writes crosscheck_verify.json
    A = json.load(open(os.path.join(ROOT, "data", "summary.json")))
    B = json.load(open(os.path.join(ROOT, "data", "crosscheck_verify.json")))
    C = json.load(open(os.path.join(ROOT, "data", "crosscheck_offline.json")))
    outcome = {r["step"]: r["live"] for r in C["rows"]}
    rows = [
        ("transactions sent", A["transactions"]["sent"], B["sent"], C["outcomes_total"]),
        ("accepted as planned", A["transactions"]["accepted_as_planned"], B["accepted_as_planned"],
         sum(1 for r in C["rows"] if r["live"] == "ok")),
        ("refused as planned", A["transactions"]["rejected_as_planned"], B["rejected_as_planned"],
         sum(1 for r in C["rows"] if r["live"] != "ok" and r["agree"])),
        ("outcomes matched by the other derivation", None, B["independent_predictions_agree"], C["outcomes_agree"]),
        ("refusals by code", A["rejections_by_code"], B["rejections_by_code"], None),
        ("fee total, wei", A["cost"]["fee_total_wei"], B["fee_wei"]["total"], None),
        ("distinct fees, wei", A["cost"]["distinct_fees_wei"], B["fee_wei"]["distinct"], None),
        ("storage total, bytes (chain read / offline re-execution)", A["storage"]["total_bytes"],
         C["storage_total_bytes"]["live"], C["storage_total_bytes"]["offline"]),
        ("log head", A["registry_final"]["log_head"], B["log_head"], C["log_head"]["offline"]),
        ("burned LMS leaves", A["registry_final"]["lms_leaves_burned"], B["lms_leaves_burned"],
         C["storage_by_map"]["lms_used"]["offline"]["entries"]),
        ("keys", A["registry_final"]["keys"], B["keys"], C["storage_by_map"]["keys"]["offline"]["entries"]),
    ]
    table = []
    for name, a, b, c in rows:
        vals = [v for v in (a, b, c) if v is not None]
        ok = all(v == vals[0] for v in vals)
        rc |= 0 if ok else 1
        table.append({"number": name, "analyze": a, "verify": b, "offline_reexecution": c, "agree": ok})
    controls = []
    for base, treated, what in CONTROLS:
        ok = outcome[base] == "ok" and outcome[treated] != "ok"
        rc |= 0 if ok else 1
        controls.append({"control": base, "control_outcome": outcome[base], "treated": treated,
                         "treated_outcome": outcome[treated], "varied": what, "as_expected": ok})
    json.dump({"headline": table, "controls": controls}, open(os.path.join(ROOT, "data", "headline_crosscheck.json"), "w"),
              indent=1, sort_keys=True, default=str)
    for t in table:
        print("%-58s %s" % (t["number"], "AGREE" if t["agree"] else "DISAGREE: %r" % t))
    for c in controls:
        print("control %-36s %-4s | treated %-28s %-15s %s" % (c["control"], c["control_outcome"], c["treated"],
                                                               c["treated_outcome"], "ok" if c["as_expected"] else "FAIL"))
    rc |= sh(["scripts/manifest.py"])
    rc |= sh(["verify.py"])                             # final pass: must be clean, including the manifest
    rc |= sh(["scripts/leak_scan.py"])
    print("REPRODUCE:", "ALL AGREE" if rc == 0 else "FAILED")
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main())
