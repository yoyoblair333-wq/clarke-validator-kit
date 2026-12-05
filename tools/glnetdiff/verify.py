#!/usr/bin/env python3
"""Re-check every glnetdiff result. Standard library only.

  python3 verify.py                    # offline: manifest, keccak vectors, planted fixture, golden report from the committed snapshot
  python3 verify.py --sources DIR      # also: snapshot rebuilt from the pinned sources, independent 30-item spot check,
                                       # negative controls, runtime under 10 s  (fetch DIR with ./fetch_sources.sh DIR)

Writes results/verify_results.json when --write is given.
"""
import argparse
import gzip
import hashlib
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RESULTS = os.path.join(HERE, "results")


def check_manifest():
    bad, n = [], 0
    for ln in open(os.path.join(HERE, "MANIFEST.sha256")):
        h, rel = ln.rstrip("\n").split("  ", 1)
        n += 1
        p = os.path.join(HERE, rel)
        if not os.path.exists(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
            bad.append(rel)
    return {"files": n, "mismatched": bad, "pass": not bad}


def check_keccak():
    from glnetdiff.keccak import checksum_ok, keccak256, selector
    ok = (keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
          and selector("transfer(address,uint256)") == "0xa9059cbb"
          and selector("getAddress(string)") == "0xbf40fac1"
          and checksum_ok("0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed")
          and not checksum_ok("0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAeD"))
    return {"pass": ok}


def strip_runtime(report):
    r = dict(report)
    r.pop("runtime_s", None)
    return r


def check_golden():
    from glnetdiff.core import analyze
    snap = json.load(gzip.open(os.path.join(RESULTS, "snapshot.json.gz"), "rt"))
    res = analyze(snap)
    want = json.load(open(os.path.join(RESULTS, "report.json")))
    same = json.dumps(strip_runtime(res), sort_keys=True) == json.dumps(strip_runtime(want), sort_keys=True)
    return {"changes": len(res["changes"]), "findings": len(res["findings"]), "drift": res["drift"], "pass": same}


# ---------- independent raw reader for the spot check (shares no code with glnetdiff) ----------

def _sig_type(p):
    t = p["type"]
    if t[:5] == "tuple":
        return "(" + ",".join(_sig_type(c) for c in p["components"]) + ")" + t[5:]
    return t


def _raw_abi_index(abi):
    idx = {}
    for e in abi:
        t = e.get("type", "function")
        if t in ("function", "event", "error"):
            idx["%s:%s(%s)" % (t, e["name"], ",".join(_sig_type(p) for p in e.get("inputs", [])))] = e
    return idx


def _raw_artifacts(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        for f in fn:
            if f.endswith(".json"):
                a = json.load(open(os.path.join(dp, f)))
                out[a["contractName"]] = a
    return out


def _raw_book(net, name):
    b = json.load(open(os.path.join(net, name, "testnet_deployments.json")))
    grp = list(list(b.values())[0].values())[0]
    return {k: v for k, v in grp.items() if isinstance(v, str)}


def _strip_meta(code):
    import re
    b = bytes.fromhex(re.sub(r"__\$[0-9a-fA-F]{34}\$__", "0" * 40, code[2:]))
    n = int.from_bytes(b[-2:], "big")
    return b[: len(b) - n - 2]


def spot_check(sources, report, n=30):
    net = os.path.join(sources, "genlayer-networks")
    a_name, b_name = report["pair"]
    A_book, B_book = _raw_book(net, a_name), _raw_book(net, b_name)
    A_art, B_art = _raw_artifacts(os.path.join(net, a_name, "abi")), _raw_artifacts(os.path.join(net, b_name, "abi"))
    A_readme = open(os.path.join(net, a_name, "README.md")).read()
    B_readme = open(os.path.join(net, b_name, "README.md")).read()
    index = {d["name"]: d for d in json.load(open(os.path.join(net, "index.json")))["deployments"]}
    pop = sorted((c for c in report["changes"] if c["category"] != "book.key_unchanged"), key=lambda c: (c["code"], c["category"], c["subject"]))
    sample = random.Random(19).sample(pop, 30) if n == 30 else pop
    rows = []
    for c in sample:
        cat, s = c["category"], c["subject"]
        try:
            if cat == "book.key_added":
                ok = s in B_book and s not in A_book and B_book[s] == c["address"]
            elif cat == "book.key_removed":
                ok = s in A_book and s not in B_book and A_book[s] == c["address"]
            elif cat == "book.key_repointed":
                ok = A_book[s] == c["before"] and B_book[s] == c["after"] and A_book[s].lower() != B_book[s].lower()
            elif cat in ("book.alias_added", "book.alias_removed"):
                bk, ok_side = (B_book, A_book) if cat.endswith("added") else (A_book, B_book)
                ks = c["keys"]
                ok = len({bk[k].lower() for k in ks}) == 1 and len([k for k in bk if bk[k].lower() == bk[ks[0]].lower()]) == len(ks) \
                    and not (all(k in ok_side for k in ks) and len({ok_side[k].lower() for k in ks}) == 1
                             and len([k for k in ok_side if ok_side[k].lower() == ok_side[ks[0]].lower()]) == len(ks))
            elif cat == "artifact.added":
                ok = s in B_art and s not in A_art
            elif cat == "artifact.removed":
                ok = s in A_art and s not in B_art
            elif cat == "artifact.moved":
                ok = A_art[s]["sourceName"] != B_art[s]["sourceName"]
            elif cat == "artifact.code_changed":
                ok = _strip_meta(A_art[s]["deployedBytecode"]) != _strip_meta(B_art[s]["deployedBytecode"])
            elif cat == "entry.added":
                ok = c["entry"] in _raw_abi_index(B_art[c["artifact"]]["abi"]) and c["entry"] not in _raw_abi_index(A_art[c["artifact"]]["abi"])
            elif cat == "entry.removed":
                ok = c["entry"] in _raw_abi_index(A_art[c["artifact"]]["abi"]) and c["entry"] not in _raw_abi_index(B_art[c["artifact"]]["abi"])
            elif cat == "entry.signature_changed":
                art = s.split(".")[0]
                ia, ib = _raw_abi_index(A_art[art]["abi"]), _raw_abi_index(B_art[art]["abi"])
                ok = c["before"] in ia and c["before"] not in ib and c["after"] in ib and c["after"] not in ia
            elif cat in ("function.mutability_changed", "function.outputs_changed", "event.indexing_changed"):
                art, ent = s.split(" ", 1)
                ea, eb = _raw_abi_index(A_art[art]["abi"])[ent], _raw_abi_index(B_art[art]["abi"])[ent]
                if cat == "function.mutability_changed":
                    ok = ea["stateMutability"] != eb["stateMutability"]
                elif cat == "function.outputs_changed":
                    ok = [_sig_type(p) for p in ea["outputs"]] != [_sig_type(p) for p in eb["outputs"]]
                else:
                    ok = [p.get("indexed") for p in ea["inputs"]] != [p.get("indexed") for p in eb["inputs"]]
            elif cat.startswith("param."):
                def row(text, name):
                    text = text.split("## Parameters", 1)[1].split("\n## ", 1)[0]
                    for ln in text.split("\n"):
                        cells = [x.strip() for x in ln.strip().strip("|").split("|")]
                        if ln.startswith("|") and cells[0] == name:
                            return " ".join(cells[1].split())
                    return None
                ra, rb = row(A_readme, s), row(B_readme, s)
                ok = {"param.added": ra is None and rb == c.get("after"), "param.removed": rb is None and ra == c.get("before"),
                      "param.changed": ra == c.get("before") and rb == c.get("after") and ra != rb}[cat]
            elif cat == "index.changed":
                ok = index[a_name][s] == c["before"] and index[b_name][s] == c["after"]
            else:
                ok = False
        except (KeyError, ValueError, IndexError) as e:
            ok = False
            c = dict(c, error=str(e))
        rows.append({"category": cat, "subject": s, "correct": bool(ok)})
    return {"population": len(pop), "sampled": len(rows), "correct": sum(r["correct"] for r in rows), "items": rows,
            "pass": all(r["correct"] for r in rows) and len(rows) == (30 if n == 30 else len(pop))}


def check_sources(sources):
    from glnetdiff.core import analyze, build_snapshot
    from glnetdiff.sources import load_lock
    t0 = time.time()
    srcs = load_lock(os.path.join(HERE, "sources.lock.json"), sources)
    snap = build_snapshot(srcs)
    res = analyze(snap)
    runtime = time.time() - t0
    committed = json.load(gzip.open(os.path.join(RESULTS, "snapshot.json.gz"), "rt"))
    same_snap = json.dumps(snap, sort_keys=True) == json.dumps(committed, sort_keys=True)
    heads = {}
    for name, s in srcs.items():
        head = os.path.join(s.root, ".git", "HEAD")
        heads[name] = os.path.exists(head)
    return {"snapshot_matches_committed": same_snap, "runtime_s": round(runtime, 3), "runtime_under_10s": runtime < 10,
            "pass": same_snap and runtime < 10}, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sources")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    out = {"manifest": check_manifest(), "keccak": check_keccak()}
    from tests.test_planted import run as planted
    out["planted_fixture"] = planted()
    out["golden_report"] = check_golden()
    os.environ["NO_PROXY"] = ",".join(x for x in (os.environ.get("NO_PROXY"), "127.0.0.1") if x)
    from tests.test_live_mock import run as live_mock
    bad, n = live_mock()
    bad2, _ = live_mock(tamper="Staking")
    out["live_mode_mock"] = {"calls": n, "clean_failures": len(bad), "tampered_failures": [b["check"] for b in bad2],
                             "note": "local mock server only; untested against the real chain RPC",
                             "pass": not bad and [b["check"] for b in bad2] == ["getAddress(Staking)"]}
    if args.sources:
        out["rebuild"], res = check_sources(args.sources)
        out["spot_check"] = spot_check(args.sources, json.load(open(os.path.join(RESULTS, "report.json"))))
        full = spot_check(args.sources, json.load(open(os.path.join(RESULTS, "report.json"))), n=None)
        full.pop("items")
        full["note"] = "supplementary, not pre-registered: every reported change (except unchanged keys) re-checked by the independent reader"
        out["independent_all_changes"] = full
        from tests.negative_controls import main as nc
        out["negative_controls"] = nc(args.sources)
        out["negative_controls"]["pass"] = out["negative_controls"]["passed"] == out["negative_controls"]["total"]
    else:
        out["skipped"] = "rebuild, spot check and negative controls need --sources (./fetch_sources.sh DIR)"
    summary = {k: v.get("pass") for k, v in out.items() if isinstance(v, dict)}
    out["summary"] = summary
    out["all_pass"] = all(summary.values())
    print(json.dumps({"summary": summary, "all_pass": out["all_pass"]}, indent=1))
    if args.write:
        with open(os.path.join(RESULTS, "verify_results.json"), "w") as f:
            json.dump(out, f, indent=1, sort_keys=True)
            f.write("\n")
    return 0 if out["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
