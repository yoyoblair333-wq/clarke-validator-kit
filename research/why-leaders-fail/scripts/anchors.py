"""Known-cause anchor set, built from receipts other kit studies already recorded on Studionet (cited, not copied).

Sources (read from the kit working tree; SHA-256 of each file is written to data/anchors.json):
  research/direct-mode-fidelity/data/studionet.jsonl   (deployed micro-contracts with a designed failure each)
  research/genvm-lint-ground-truth/data/runtime/*.json (lint ground-truth contracts on Studionet)
The label of each anchor comes from the case's *design* (its id / title in the source study), not from its receipt.
Every SUCCESS receipt in the same files is an anchor for NO_ERROR.

python3 -I scripts/anchors.py  -> data/anchors.json
"""
import base64
import glob
import hashlib
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.dirname(os.path.dirname(HERE))
DMF = "research/direct-mode-fidelity/data/studionet.jsonl"
LINT = "research/genvm-lint-ground-truth/data/runtime"

# Design label per case id (direct-mode-fidelity cases/cases.py titles; lint study corpus names)
DMF_LABEL = {
    "EXC01": "UNCAUGHT_EXCEPTION", "EXC02": "UNCAUGHT_EXCEPTION", "EXC03": "UNCAUGHT_EXCEPTION",
    "ROLL01": "DELIBERATE_REVERT", "ROLL02": "UNCAUGHT_EXCEPTION", "ROLL03": "DELIBERATE_REVERT",
    "ROLL04": "DELIBERATE_REVERT", "UERR01": "DELIBERATE_REVERT", "UERR02": "DELIBERATE_REVERT",
    "OVF01": "UNCAUGHT_EXCEPTION", "REC01": "UNCAUGHT_EXCEPTION",
    "FLT01": "RETURN_NOT_ENCODABLE", "FLT04": "RETURN_NOT_ENCODABLE", "RET02": "RETURN_NOT_ENCODABLE",
    "RET03": "RETURN_NOT_ENCODABLE", "RET05": "RETURN_NOT_ENCODABLE", "NDV02": "RETURN_NOT_ENCODABLE",
    "CALL03": "CALL_ARGS_MISMATCH", "DISP01": "CALL_NOT_ALLOWED", "DISP02": "CALL_NOT_ALLOWED",
    "DISP04": "CALL_NOT_ALLOWED", "MSG01": "HOST_REFUSED", "MSG02": "NONDET_RULE", "NDW04": "NONDET_RULE",
    "NDL03": "NONDET_RULE", "NDV03": "NONDET_RULE", "SBX02": "UNSUPPORTED_ENV", "SBX03": "UNSUPPORTED_ENV",
}
LINT_PREFIX_LABEL = [
    ("CTL-syntax", "CONTRACT_SYNTAX"), ("E010", "NONDET_RULE"), ("E023", "NONDET_RULE"), ("E024", "NONDET_RULE"),
    ("E025", "NONDET_RULE"), ("E026", "NONDET_RULE"), ("E011", "CONTRACT_SHAPE"), ("E012", "CONTRACT_SHAPE"),
    ("E105", "CONTRACT_SHAPE"), ("E014", "STORAGE_TYPE"), ("E015", "STORAGE_TYPE"), ("E016", "STORAGE_TYPE"),
    ("E104", "UNCAUGHT_EXCEPTION"), ("GAP-", "UNSUPPORTED_ENV"), ("W001", "UNSUPPORTED_ENV"),
    ("W004-neg-UserError", "DELIBERATE_REVERT"), ("W004", "UNCAUGHT_EXCEPTION"), ("W010", "INVALID_PACKAGE"),
]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def dmf_records():
    out = []
    for line in open(os.path.join(KIT, DMF)):
        d = json.loads(line)
        r = d.get("receipt")
        if not r or "leader_execution_result" not in r:
            continue
        lr = r.get("leader_result") or {}
        if isinstance(lr, str):  # raw base64 result bytes (two SUCCESS receipts are stored this way)
            lr = {"status": "return", "payload": None}
        st = lr.get("status")
        payload = lr.get("payload")
        g = r.get("genvm") or {}
        if r["leader_execution_result"] == "SUCCESS":
            kind, msg = 0, ""
        else:
            kind = {"rollback": 1, "contract_error": 2}.get(st)
            msg = payload if isinstance(payload, str) else json.dumps(payload)
        rb = base64.b64encode(bytes([kind]) + msg.encode()).decode() if kind is not None else None
        out.append({"source": DMF, "case": d["case"], "tx": d["tx"],
                    "label": "NO_ERROR" if r["leader_execution_result"] == "SUCCESS" else DMF_LABEL.get(d["case"]),
                    "rec": {"leader": {"execution_result": r["leader_execution_result"], "result_b64": rb,
                                       "error_code": g.get("error_code"), "raw_error": g.get("raw_error"),
                                       "stderr": g.get("stderr") or ""}}})
    return out


def lint_records():
    out = []
    for f in sorted(glob.glob(os.path.join(KIT, LINT, "*.json"))):
        name = os.path.basename(f)[:-5]
        d = json.load(open(f))
        calls = d.get("calls") or []
        calls = list(calls.values()) if isinstance(calls, dict) else calls
        if isinstance(d.get("deploy"), dict):
            calls = [d["deploy"]] + calls
        for c in calls:
            if not isinstance(c, dict) or not c.get("leader"):
                continue
            l0 = c["leader"][0]
            if l0.get("execution_result") == "SUCCESS":
                label = "NO_ERROR"
            else:
                label = next((lab for p, lab in LINT_PREFIX_LABEL if name.startswith(p)), None)
            out.append({"source": f"{LINT}/{name}.json", "case": name, "tx": c.get("hash"), "label": label,
                        "rec": {"leader": {k: l0.get(k) for k in
                                           ("execution_result", "result_b64", "error_code", "raw_error", "stderr")}}})
    return out


def main():
    recs = dmf_records() + lint_records()
    files = sorted({r["source"] for r in recs})
    doc = {"inputs": {p: sha(os.path.join(KIT, p)) for p in files},
           "anchors": [r for r in recs if r["label"] is not None]}
    with open(os.path.join(HERE, "data", "anchors.json"), "w") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
        fh.write("\n")
    n_err = sum(1 for r in doc["anchors"] if r["label"] != "NO_ERROR")
    print(f"anchors: {len(doc['anchors'])} ({n_err} with a designed failure) from {len(files)} files")


if __name__ == "__main__":
    main()
