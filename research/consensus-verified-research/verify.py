#!/usr/bin/env python3
"""
Independent verifier for consensus-verified-research.

Shares no code with cvr.py or the contract: it re-reads the raw files (data/live_run.json,
data/claims.json, the kit's own data files at the pinned commit via `git show`) and re-derives
every headline number with its own parsing. Then it compares with data/summary.json and
data/results.csv and with each study manifest, and writes data/verify_report.json with PASS/FAIL
per number. Standard library only.

    python verify.py          exit code 0 only if every check passes
"""
import ast
import csv
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
D = os.path.join(HERE, "data")


def at_ref(ref, path):
    return subprocess.run(["git", "show", f"{ref}:{path}"], cwd=KIT, capture_output=True, check=True).stdout


def record_of(step):
    v = step.get("returned")
    if isinstance(v, dict):
        return v
    if not isinstance(v, str) or v in ("", "null"):
        return {}
    try:
        return json.loads(v)
    except ValueError:
        return ast.literal_eval(v)


# Ground truth, written by hand from each data file's structure: does the file support the claim?
# Each function gets the raw bytes and returns (supported, what the file says).
def _j(b):
    return json.loads(b)


def _csv(b):
    return list(csv.DictReader(b.decode().splitlines()))


def gt_C01(b, alt=None):
    s = _j(b)
    want = alt or (4945, 21627)
    return (s["bradbury"]["rounds"], s["d3"]["rounds"]) == want, f"{s['bradbury']['rounds']}, {s['d3']['rounds']}"


def gt_C02(b):
    s = _j(b)
    tot, fin, ma = s["genlayer_txs"], s["status"]["FINALIZED"], s["result"]["MAJORITY_AGREE"]
    return (tot, fin, ma) == (238, 238, 233) and round(100 * ma / tot, 1) == 97.9, f"{tot}, {fin}, {ma}"


def gt_C03(b):
    s = _j(b)["bradbury"]
    o = s["on_time_blocks_after_start"]
    return (s["slashes"], o["min"], o["max"], o["median"]) == (12, 128, 361, 226), f"{s['slashes']}, {o['min']}, {o['max']}, {o['median']}"


def _replay(b):
    r = _j(b)["replay"]
    return {"ran": r["status"]["ran"], "exact": r["ran_classes"]["exact"]}


def gt_C04(b, alt=None):
    r = _replay(b)
    return (r["exact"], r["ran"]) == (alt or (1451, 1465)), f"{r['exact']}, {r['ran']}"


def gt_C05(b):
    s = _j(b)["inputs"]
    return (s["transactions"], s["llm_calls_rebuilt"]) == (408, 1965), f"{s['transactions']}, {s['llm_calls_rebuilt']}"


def gt_C06(b):
    s = _j(b)["inputs"]
    idle = s["seats_total"] - s["seats_ran"]
    return (idle, s["seats_total"], round(100 * idle / s["seats_total"])) == (898, 3066, 29), f"{idle}, {s['seats_total']}"


def gt_C07(b):
    s = _j(b)["bans"]
    return (s["Bradbury"], s["retired"]) == (6, 224), f"{s['Bradbury']}, {s['retired']}"


def gt_C08(b):
    s = _j(b)
    rounds = s["sample"]["rounds"]
    err = s["leader_execution"]["ERROR"]
    return (err, rounds, round(100 * err / rounds)) == (1380, 5345, 26), f"{err}, {rounds}"


def gt_C09(b):
    t = _j(b)["totals"]
    tot = (t["first_bans_on_exactly_the_third_strike"], t["validator_epochs_with_a_ban"])
    return tot == (441, 441), f"{tot[0]}, {tot[1]}"


def gt_C10(b):
    r = next(x for x in _csv(b) if x["network"] == "bradbury")
    v = (int(r["five_seat_rounds"]), float(r["pivotal_share_lower_pct"]), float(r["pivotal_share_upper_pct"]))
    return v == (4945, 0.52, 2.53), f"{v[0]}, {v[1]}, {v[2]}"


GROUND = {"C01": gt_C01, "C02": gt_C02, "C03": gt_C03, "C04": gt_C04, "C05": gt_C05, "C06": gt_C06, "C07": gt_C07,
          "C08": gt_C08, "C09": gt_C09, "C10": gt_C10,
          "F01": lambda b: gt_C01(b, (4954, 21627)), "F02": lambda b: gt_C04(b, (1465, 1465))}


def main():
    run = json.load(open(os.path.join(D, "live_run.json")))
    claims = json.load(open(os.path.join(D, "claims.json")))["claims"]
    summary = json.load(open(os.path.join(D, "summary.json")))
    rows = {r["id"]: r for r in csv.DictReader(open(os.path.join(D, "results.csv")))}
    ref = run["ref"]
    steps = {s.get("claim_id"): s for s in run["steps"] if s.get("claim_id") and s.get("kind", "claim") == "claim"}
    checks = []

    def check(name, mine, theirs, where):
        checks.append({"number": name, "recomputed": mine, "reported": theirs, "reported_in": where,
                       "result": "PASS" if mine == theirs else "FAIL"})

    per_claim = []
    for c in claims:
        b = at_ref(ref, c["data_path"])
        truth, says = GROUND[c["id"]](b)
        s = steps.get(c["id"], {})
        rec = record_of(s)
        votes = [str(v).lower() for v in (s.get("votes") or {}).values()]
        per_claim.append({"id": c["id"], "ground_truth_supported": truth, "file_says": says,
                          "expected_in_claims_json": c["expected"], "consensus": s.get("result"),
                          "contract_supported": rec.get("supported"), "contract_value_found": rec.get("value_found"),
                          "sha_matches_file_at_ref": rec.get("data_sha256") == hashlib.sha256(b).hexdigest(),
                          "agree": votes.count("agree"), "votes": len(votes)})
        check(f"{c['id']} ground truth equals 'expected' in claims.json", truth, c["expected"], "data/claims.json")
        check(f"{c['id']} data file SHA-256 recorded on chain equals the file at {ref[:7]}", True,
              per_claim[-1]["sha_matches_file_at_ref"], "data/live_run.json")
        r = rows.get(c["id"], {})
        mine = str(rec.get("supported")) if s.get("result") == "MAJORITY_AGREE" else ""
        check(f"{c['id']} supported (results.csv)", mine, r.get("supported"), "data/results.csv")

    t = [p for p in per_claim if p["ground_truth_supported"]]
    f = [p for p in per_claim if not p["ground_truth_supported"]]
    check("true claims checked", len(t), summary["true_claims"], "data/summary.json")
    def decided(p, val):
        return p["consensus"] == "MAJORITY_AGREE" and p["contract_supported"] is val
    check("true claims confirmed by consensus", sum(decided(p, True) for p in t), summary["true_confirmed"], "data/summary.json")
    check("false controls checked", len(f), summary["false_controls"], "data/summary.json")
    check("false controls rejected by consensus", sum(decided(p, False) for p in f), summary["false_rejected"], "data/summary.json")
    check("claim transactions MAJORITY_AGREE", sum(p["consensus"] == "MAJORITY_AGREE" for p in per_claim), summary["majority_agree"], "data/summary.json")
    check("final-round agree votes", sum(p["agree"] for p in per_claim), summary["final_round_votes"]["agree"], "data/summary.json")
    check("final-round seats (incl. idle)", sum(p["votes"] for p in per_claim), summary["final_round_votes"]["total"], "data/summary.json")
    check("claims not decided (no MAJORITY_AGREE)", sorted(p["id"] for p in per_claim if p["consensus"] != "MAJORITY_AGREE"),
          sorted(summary["not_determined"]), "data/summary.json")

    # the per-round history straight from the chain (gen_getTransaction), parsed here without cvr.py
    hist = json.load(open(os.path.join(D, "history.json")))["transactions"]
    expected = {c["id"]: c["expected"] for c in claims + json.load(open(os.path.join(D, "claims.json"))).get("followups", [])}
    main = [h for h in hist if h["kind"] == "claim"]
    dissent = sorted(h["claim_id"] for h in main if any(
        st["mode"] != "leader" and str(st["vote"]).lower() in ("disagree", "timeout") for rd in h["rounds"] for st in rd["seats"]))
    check("claims with a disagree or timeout vote in any round", dissent, sorted(summary["split_claims"]), "data/summary.json")
    check("consensus rounds used by the 12 main claims", sum(len(h["rounds"]) for h in main), summary["rounds_main"], "data/summary.json")
    lead_total = sum(len(h["rounds"]) for h in hist)
    lead_ok = sum(1 for h in hist for rd in h["rounds"] if (rd.get("leader_verdict") or {}).get("supported") is expected[h["claim_id"]])
    check("leader verdicts, all rounds of all check_claim txs", lead_total, summary["leader_verdicts_all_rounds"]["total"], "data/summary.json")
    check("leader verdicts that match ground truth", lead_ok, summary["leader_verdicts_all_rounds"]["matches_expected"], "data/summary.json")
    dep = next(s for s in run["steps"] if s["name"] == "deploy")
    check("SHA-256 of contracts/claim_checker.py equals the deployed source",
          hashlib.sha256(open(os.path.join(HERE, "contracts", "claim_checker.py"), "rb").read()).hexdigest(),
          dep["source_sha256"], "data/live_run.json")
    check("deploy MAJORITY_AGREE", "MAJORITY_AGREE", dep.get("result"), "data/live_run.json")
    own = []
    for h in hist:
        for i, rd in enumerate(h["rounds"]):
            la = [st["address"] for st in rd["seats"] if st["mode"] == "leader"]
            if any(st["mode"] != "leader" and la and st["address"] == la[0] and str(st["vote"]).lower() == "disagree"
                   for st in rd["seats"]):
                own.append(f"{h['name']} round {i + 1}")
    check("rounds where the leader's own node, re-checking as a validator, disagreed with its own output",
          sorted(own), sorted(summary["leader_verdicts_all_rounds"]["own_node_disagreed"]), "data/summary.json")
    rep = {(e["kind"], e["id"]): e for e in summary["followups_and_repeats"]}
    for h in hist:
        if h["kind"] == "claim":
            continue
        step = next(s for s in run["steps"] if s.get("tx") == h["tx"])
        rec = record_of(step) if step.get("result") == "MAJORITY_AGREE" else {}
        check(f"{h['kind']} {h['claim_id']} final status / supported", [h["final_status"], rec.get("supported")],
              [rep[(h["kind"], h["claim_id"])]["final"], rep[(h["kind"], h["claim_id"])]["supported"]], "data/summary.json")
    check("check_claim transactions on chain = history entries",
          sum(1 for s in run["steps"] if s.get("method") == "check_claim"), len(hist), "data/history.json")
    check("studies covered", len({c["study"] for c in claims}), summary["studies"], "data/summary.json")
    check("transactions sent", sum(1 for s in run["steps"] if s.get("tx")), summary["transactions_sent"], "data/summary.json")
    check("false controls whose numbers all appear in the data file",
          sorted(c["id"] for c in claims if not c["expected"] and all(
              n.replace(",", "") in at_ref(ref, c["data_path"]).decode() for n in __import__("re").findall(r"\d[\d,]*", c["claim"]))),
          sorted(summary["literal_check_would_pass_false_controls"]), "data/summary.json")

    # manifests: recompute each root from the files at the pinned commit, and compare with the anchor tx args
    anchors = {s["args"][0]: s for s in run["steps"] if s.get("method") == "anchor_manifest"}
    for name in sorted(os.listdir(os.path.join(D, "manifests"))):
        m = json.load(open(os.path.join(D, "manifests", name)))
        lines = []
        for e in sorted(m["files"], key=lambda e: e["path"]):
            b = at_ref(m["commit"], e["path"])
            lines.append(f"{hashlib.sha256(b).hexdigest()}  {len(b)}  {e['path']}\n")
        root = hashlib.sha256("".join(lines).encode()).hexdigest()
        check(f"manifest root {m['study']}", root, m["root_sha256"], f"data/manifests/{name}")
        a = anchors.get(m["study"])
        check(f"anchored root {m['study']} (MAJORITY_AGREE)", [root, "MAJORITY_AGREE"],
              [a["args"][1] if a else None, a.get("result") if a else None], "data/live_run.json")

    ok = all(c["result"] == "PASS" for c in checks)
    out = {"ref": ref, "all_pass": ok, "passed": sum(c["result"] == "PASS" for c in checks), "checks_total": len(checks),
           "per_claim": per_claim, "checks": checks}
    with open(os.path.join(D, "verify_report.json"), "w") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")
    for c in checks:
        if c["result"] != "PASS":
            print("FAIL", c["number"], c["recomputed"], "!=", c["reported"])
    print(f"verify: {out['passed']}/{out['checks_total']} PASS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
