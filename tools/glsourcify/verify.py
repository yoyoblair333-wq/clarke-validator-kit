"""Re-prove every result in this folder from the files in it. Standard library only, offline.

    python3 -I verify.py

Checks (PREREG.md S6): S1 controls re-run; the canonicaliser copies in the contracts; every live verdict
recomputed from the recorded chain bytes; on-chain registry records equal to the CLI; bounty outcomes;
consensus on every transaction; S2-S4 summaries; MANIFEST.sha256; and negative controls that must fail.
"""
import ast
import base64
import copy
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from glsourcify import calldata  # noqa: E402
from glsourcify.canon import gs_canon, gs_compare  # noqa: E402
from glsourcify.core import build_verdict  # noqa: E402
from glsourcify.keccak import keccak256, to_checksum  # noqa: E402
import run_controls  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    return bool(ok)


def rd(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        return f.read()


def jl(rel):
    return json.loads(rd(rel))


# ---------------------------------------------------------------- S1
def s1(expected=None):
    res = run_controls.run() if expected is None else None
    if expected is not None:  # negative control path: grade against a tampered expectation list
        rows = []
        for c in expected["cases"]:
            r = gs_compare(run_controls.load(c["onchain"]), run_controls.load(c["claimed"]))
            rows.append(run_controls.check(c, r))
        return sum(rows)
    return res


def check_s1():
    res = s1()
    fails = [x["id"] for x in res["rows"] if not x["pass"]]
    check("S1 controls: 48/49 pre-registered pass; the one miss is C03", res["passed"] == 48 and fails == ["C03"],
          f"{res['passed']}/{res['cases']}, misses {fails}")
    a, b = rd("contracts/demo_target.py").decode(), rd("cases/files/C03.claimed.bin").decode()
    check("S1 C03 is a wrong expectation: the AST oracle also says the files differ (spaces went into the docstring)",
          ast.dump(ast.parse(a)) != ast.dump(ast.parse(b)))
    check("S1 post-hoc C03b (spaces outside strings) is EQUIVALENT", res["posthoc_passed"] == 1 and len(res["posthoc"]) == 1)
    ver = "%d.%d" % sys.version_info[:2]
    rec = jl(f"data/controls_py{ver}.json" if os.path.exists(os.path.join(ROOT, f"data/controls_py{ver}.json")) else "data/controls_py3.13.json")
    check(f"S1 recorded run (Python {rec['python']}) equals this re-run", [(x["id"], x["got"]) for x in rec["rows"]] == [(x["id"], x["got"]) for x in res["rows"]])
    first = jl("data/controls_first_run.json")
    check("S1 first graded run recorded and identical in verdicts", [(x["id"], x["got"]["source_match"]) for x in first["rows"]]
          == [(x["id"], x["got"]["source_match"]) for x in res["rows"]])


# ---------------------------------------------------------------- contracts
B, E = "# --- BEGIN glsourcify canon ---\n", "# --- END glsourcify canon ---\n"


def block(text):
    return text[text.index(B):text.index(E) + len(E)]


def check_contracts(texts=None):
    canon = block(rd("glsourcify/canon.py").decode())
    texts = texts or {n: rd("contracts/" + n).decode() for n in ("source_registry.py", "patch_bounty.py")}
    return all(block(t) == canon for t in texts.values())


# ---------------------------------------------------------------- live
def deploy_from(ev):
    d = ev["deploy"]
    if d is None:
        return None
    return {"hash": d["hash"], "type": d["type"], "to_address": d["to_address"],
            "contract_code": base64.b64decode(d["contract_code_b64"]), "calldata": base64.b64decode(d["calldata_b64"])}


def recompute(run, entry, ctor=None):
    ev = entry["evidence"]
    on = base64.b64decode(ev["onchain_b64"]) if ev["onchain_b64"] is not None else None
    return build_verdict(run["chain_id"], run["target"], on, rd(entry["claim"]), deploy_from(ev), ctor)


def live_checks(run, label, strict=True):
    S = run["steps"]
    ok_all = True
    # every recorded verdict recomputes exactly from the recorded chain bytes
    for cid, e in S["L2"]["source"].items():
        ok_all &= recompute(run, e) == e["verdict"]
    exp = {"C01": ("EXACT", []), "C02": ("EQUIVALENT", []), "C11": ("NO_MATCH", ["HEADER_DIFFERS"]),
           "C19": ("NO_MATCH", ["BODY_DIFFERS"]), "C28": ("NO_MATCH", ["BODY_DIFFERS"])}
    l2 = all((S["L2"]["source"][c]["verdict"]["source_match"], S["L2"]["source"][c]["verdict"]["reasons"]) == exp[c]
             and S["L2"]["source"][c]["verdict"]["deploy_code"] == "SAME" for c in exp)
    base_entry = S["L2"]["source"]["C01"]
    kexp = {"K1": "MATCH"} | {f"K{i}": "NO_MATCH" for i in range(2, 9)}
    kok = all(recompute(run, base_entry, S["L2"]["constructor"][k]["claim"])["constructor"] == kexp[k] == S["L2"]["constructor"][k]["constructor"]
              for k in kexp)
    # the deploy calldata decodes, with the stdlib decoder, to the constructor recorded at deploy time
    cd = calldata.constructor_from_calldata(base64.b64decode(base_entry["evidence"]["deploy"]["calldata_b64"]))
    dec = cd == {"args": run["constructor_deployed"], "kwargs": {}}
    # registry records equal the CLI tuple; the two runs of each claim are identical
    on = base64.b64decode(base_entry["evidence"]["onchain_b64"])
    recs = S["L3_records"]
    par = True
    order = ["C01", "C02", "C11", "C19", "C28"]
    for i, rec in enumerate(recs[:10]):
        cid = order[i % 5]
        c = gs_compare(on, rd(S["L2"]["source"][cid]["claim"]))
        par &= (rec["source_match"], rec["onchain_sha256"], rec["onchain_canon_sha256"], rec["claimed_canon_sha256"], rec["reasons"],
                rec["claimed_sha256"]) == (c["source_match"], c["onchain_sha256"], c["onchain_canon_sha256"], c["claimed_canon_sha256"],
                                          c["reasons"], c["claimed_sha256"])
    twice = all({k: v for k, v in recs[i].items() if k != "n"} == {k: v for k, v in recs[i + 5].items() if k != "n"} for i in range(5))
    missing = len(recs) == 11 and recs[10]["source_match"] == "NOT_FOUND"
    # consensus on every attest / claim transaction
    writes = {k: v for k, v in S.items() if (k.startswith("L3_attest") or k.startswith("L4_claim") or k.startswith("X_attest"))}
    cons = sum(v["receipt"]["result_name"] == "MAJORITY_AGREE" and v["receipt"]["status"] in ("ACCEPTED", "FINALIZED") for v in writes.values())
    deploys_ok = all(S[k]["receipt"]["status"] in ("ACCEPTED", "FINALIZED") for k in ("L1_deploy_target", "L3_deploy_registry", "L4_deploy_bounty"))
    # L4
    v2c = gs_canon(rd("contracts/demo_target_v2.py"))[0]["canon_sha256"]
    after = S.get("L4_after", {})
    l4cli = bool(after) and all(recompute(run, after[n]) == after[n]["verdict"] for n in after) \
        and (after["v1"]["verdict"]["source_match"], after["v1"]["verdict"]["deploy_code"]) == ("NO_MATCH", "CHANGED") \
        and (after["v2"]["verdict"]["source_match"], after["v2"]["verdict"]["deploy_code"]) == ("EXACT", "CHANGED")
    before, aft = S["L4_status_before"], S.get("L4_status_after", {})
    v1c = gs_canon(rd("contracts/demo_target.py"))[0]["canon_sha256"]
    l4b = run["v2_canon_sha256"] == v2c and not before["paid"]
    l4b_reason = before["attempts"][0]["fetch"] == "OK" and before["attempts"][0]["onchain_canon_sha256"] == v1c
    l4a = aft.get("paid") is True and aft["attempts"][-1]["onchain_canon_sha256"] == v2c and aft["attempts"][-1]["matches"] is True
    return {"recompute": ok_all, "L2_source": l2, "L2_constructor": kok, "calldata_decode": dec, "L3_parity": par, "L3_twice": twice,
            "L3_missing": missing, "consensus": (cons, len(writes)), "deploys": deploys_ok, "L4_cli": l4cli, "L4_before_not_paid": l4b,
            "L4_before_reason_is_no_match": l4b_reason, "L4_after_paid": l4a}


def check_live():
    run = jl("data/live/live_run.json")
    r = live_checks(run, "run2")
    for k, v in r.items():
        if k == "consensus":
            check(f"S5 run 2 consensus on attest/claim transactions", v[0] == v[1], f"{v[0]}/{v[1]}")
        else:
            check(f"S5 run 2 {k}", v)
    check("S5 run 2 upgrade was deployer-signed, leader-only, finalized",
          run["steps"]["L4_upgrade"]["receipt"]["status"] == "FINALIZED" and run["steps"]["L4_upgrade"]["receipt"]["leader_only"] is True)
    check("S5 run 2 extra: registry says NO_MATCH for the original source after the upgrade",
          run["steps"]["X_record_after_upgrade"]["source_match"] == "NO_MATCH")
    r1 = jl("data/live/run1_live_run.json")
    x = live_checks(r1, "run1")
    check("S5 run 1 (first attempt) L2, L3 parity and consensus also hold",
          x["recompute"] and x["L2_source"] and x["L2_constructor"] and x["L3_parity"] and x["L3_twice"] and x["consensus"][0] == x["consensus"][1],
          f"consensus {x['consensus'][0]}/{x['consensus'][1]}")
    check("S5 run 1 L4 failed as recorded (bounty fetched a lower-case address -> NOT_FOUND), the reason for deviation D3",
          not x["L4_after_paid"] and all(a["fetch"] == "NOT_FOUND" for a in r1["steps"]["L4_status_after"]["attempts"]))
    check("D3 evidence: the deployed run-1 bounty lower-cases the address; the committed one uses the checksum form",
          any("self.target = target.lower()" in rd("data/live/" + "run1_deployed/" + f).decode()
              for f in os.listdir(os.path.join(ROOT, "data/live/run1_deployed")) if f.startswith("bounty_")))
    return run


# ---------------------------------------------------------------- S2-S4
def check_offline_summaries():
    f = jl("data/corpus_fuzz_py3.13.json")
    lo, to = f["layout"], f["token"]
    check("S2a soundness violations = 0", len(f["soundness_violations"]) == 0, f"{f['mutants']} mutants, {f['unique_files']} files")
    check("S2b layout completeness >= 99%", lo["completeness"] >= 0.99, f"{lo['equivalent']}/{lo['oracle_same']}")
    check("S2c token mutants that change the AST are all NO_MATCH", to["no_match"] == to["oracle_differs"], f"{to['no_match']}/{to['oracle_differs']}")
    runs = [jl(f"data/crossversion_py{v}.json") for v in ("3.11", "3.12", "3.13")]
    names = sorted(set().union(*[r["files"] for r in runs]))
    bad = [n for n in names if len({json.dumps(r["files"].get(n), sort_keys=True) for r in runs}) > 1
           and all(r["files"].get(n) and not r["files"][n]["refusals"] for r in runs)]
    same = sum(len({json.dumps(r["files"].get(n), sort_keys=True) for r in runs}) == 1 for n in names)
    check("S3 identical canonical digests on 3.11/3.12/3.13 for every file no version refuses", not bad, f"{same}/{len(names)} identical")
    here = runs[2]["files"]
    mine = {}
    for n in here:
        if n.startswith("corpus/"):
            continue
        r, _ = gs_canon(rd(n))
        mine[n] = {"canon_sha256": r["canon_sha256"], "refusals": r["refusals"], "warnings": r["warnings"]}
    check("S3 recorded 3.13 digests of in-folder files equal this machine's", all(mine[n] == here[n] for n in mine) or sys.version_info[:2] != (3, 13),
          f"{len(mine)} files" + ("" if sys.version_info[:2] == (3, 13) else "; skipped strict check, not on 3.13"))
    c = jl("data/calldata_diff.json")
    check("S4 calldata decoder 5000/5000 against genlayer-py's encoder; malformed 5/5 rejected",
          c["round_trip_equal"] == 5000 and c["malformed_rejected"] == 5)
    k = jl("data/keccak_check.json")
    check("Keccak-256 and EIP-55 match eth_utils 1000/1000", k["keccak256_equal"] == 1000 and k["checksum_equal"] == 1000)
    check("Keccak-256 known vector (empty input)",
          keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470")


# ---------------------------------------------------------------- manifest
def manifest_ok(lines=None):
    lines = lines if lines is not None else rd("MANIFEST.sha256").decode().splitlines()
    bad = []
    for ln in lines:
        h, p = ln.split("  ", 1)
        try:
            if hashlib.sha256(rd(p)).hexdigest() != h:
                bad.append(p)
        except FileNotFoundError:
            bad.append(p)
    return not bad, len(lines), bad


def main():
    check_s1()
    check("Canonicaliser copied byte-for-byte into source_registry.py and patch_bounty.py", check_contracts())
    run = check_live()
    check_offline_summaries()
    ok, n, bad = manifest_ok()
    check("MANIFEST.sha256 matches every listed file", ok, f"{n} files" + (f", bad: {bad}" if bad else ""))

    # negative controls: each tampering must be caught
    neg = []
    t = copy.deepcopy(run)
    t["steps"]["L2"]["source"]["C02"]["verdict"]["source_match"] = "EXACT"
    neg.append(("tampered recorded verdict", not live_checks(t, "neg")["recompute"]))
    t = copy.deepcopy(run)
    t["steps"]["L3_records"][3]["reasons"] = []
    neg.append(("tampered registry record", not live_checks(t, "neg")["L3_parity"]))
    t = copy.deepcopy(run)
    t["steps"]["L2"]["source"]["C01"]["evidence"]["onchain_b64"] = base64.b64encode(rd("contracts/demo_target_v2.py")).decode()
    neg.append(("swapped on-chain evidence bytes", not live_checks(t, "neg")["recompute"]))
    exp = jl("cases/expected.json")
    exp["cases"][1]["expect"]["source_match"] = "EXACT"
    neg.append(("tampered expected verdict", s1(exp) < 48))
    lines = rd("MANIFEST.sha256").decode().splitlines()
    lines[0] = ("0" * 64) + lines[0][64:]
    neg.append(("tampered manifest line", not manifest_ok(lines)[0]))
    texts = {n: rd("contracts/" + n).decode() for n in ("source_registry.py", "patch_bounty.py")}
    texts["patch_bounty.py"] = texts["patch_bounty.py"].replace('"open", "importlib"', '"importlib"', 1)
    neg.append(("introspection word dropped from a contract's canon copy", not check_contracts(texts)))
    neg.append(("checksum of a lower-case address is not the lower-case address",
                to_checksum(run["target"].lower()) == run["target"] != run["target"].lower()))
    for name, caught in neg:
        check(f"negative control caught: {name}", caught)

    n_ok = sum(ok for _, ok, _ in RESULTS)
    print(f"\n{n_ok}/{len(RESULTS)} checks pass")
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
