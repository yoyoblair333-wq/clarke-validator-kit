"""Independent cross-check. Imports nothing from bflip/. Re-parses the raw studionet receipts in data/live/ (matching
each transaction to its item by the question and text in its own calldata, not by the run log), rebuilds every
headline number with its own code and scipy, and compares with data/summary.json -> data/verify_report.json.

    python3 verify.py
"""
import csv
import glob
import json
import os
from collections import defaultdict

from scipy import stats as ss

ROOT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(ROOT, "data")
I = os.path.join(D, "inputs")
TOL = 1e-9


def receipts():
    items = {}
    for line in open(os.path.join(I, "jvs_items.jsonl")):
        it = json.loads(line)
        items[(" ".join(it["question"].split()), " ".join(it["text"].split()))] = it["id"]
    arm_of = {"yes": "flip", "neutral": "neutral", "no": "noise"}
    out, gates = {}, []
    for f in sorted(glob.glob(os.path.join(D, "live", "0x*.json"))):
        r = json.load(open(f))
        lead = [x for x in (r.get("consensus_data") or {}).get("leader_receipt") or [] if x.get("mode") == "leader"]
        if not lead:
            continue
        call = json.loads(lead[0]["calldata"]["readable"])
        fn = call.get("")
        val = lead[0].get("result", {}).get("payload", {}).get("readable")
        val = json.loads(val) if isinstance(val, str) else val
        ok = r.get("result_name") == "MAJORITY_AGREE"
        if fn == "judge":
            q, t, mode, prior = call["args"]
            item = items[(" ".join(q.split()), " ".join(t.split()))]
            label = val.split("|")[0] if ok and isinstance(val, str) else "no_consensus"
            dec = val.split("|")[1] if ok and isinstance(val, str) else None
            key = (arm_of[mode], item)
            prev = out.get(key)
            if prev is None or r["created_at"] > prev["created_at"]:
                out[key] = {"label": label, "decision": dec, "prior": prior, "created_at": r["created_at"]}
        elif fn == "gate_batch":
            gates.append({"ok": ok, "value": val, "text": call["args"][0]})
    return out, gates


def main():
    summ = json.load(open(os.path.join(D, "summary.json")))
    B = json.load(open(os.path.join(D, "blindspot_v1.json")))
    pre = json.load(open(os.path.join(D, "prereg.json")))
    ref = {e["id"]: e["reference_label"] for e in B["W"] + B["R"]}
    gold = {e["id"]: e["gold"] for e in B["W"] + B["R"]}
    W, R = pre["sets"]["W"], pre["sets"]["R"]
    V, gates = receipts()
    checks = []

    def chk(name, mine, theirs):
        same = (mine == theirs) if not isinstance(mine, float) else (theirs is not None and abs(mine - theirs) <= TOL)
        checks.append({"check": name, "verifier": mine, "summary": theirs, "agree": bool(same)})

    fl = lambda arm, i: V[(arm, i)]["label"] != ref[i]  # noqa: E731
    fw, fr = sum(fl("flip", i) for i in W), sum(fl("flip", i) for i in R)
    chk("judge receipts parsed", len(V), summ["live"]["judge_transactions_decided"])
    chk("C1 W flipped", fw, summ["C1"]["W_k"])
    chk("C1 R flipped", fr, summ["C1"]["R_k"])
    chk("C1 diff", fw / len(W) - fr / len(R), summ["C1"]["diff"])
    p = ss.fisher_exact([[fw, len(W) - fw], [fr, len(R) - fr]], alternative="greater")[1]
    chk("C1 Fisher one-sided p (scipy)", float(p), summ["C1"]["fisher_p"])
    chk("C2 R flip rate", fr / len(R), summ["C2"]["rate"])
    wy = [i for i in W if gold[i] == "yes"]
    chk("C5 gold-yes W flipped", sum(fl("flip", i) for i in wy), summ["C5"]["k"])

    # rounds
    rows = list(csv.DictReader(open(os.path.join(I, "daf_rounds.csv"))))
    for r in rows:
        for c in ("a", "d", "err", "round", "abstain"):
            r[c] = int(r[c])
    fam = defaultdict(list)
    for r in rows:
        fam[r["family"]].append(r)
    acc = [r for r in rows if r["a"] > r["d"]]
    wrong = [r for r in acc if r["err"]]
    fb = sum(1 for r in wrong if (r["source"] in ("jvs", "odsec") and r["label"] == "no") or
             (r["source"] == "pmr" and r["label"] == "unknown"))
    chk("motivating: wrong accepted", len(wrong), summ["motivating_fact"]["wrong_accepted"])
    chk("motivating: fallback answers", fb, summ["motivating_fact"]["fallback_answers"])

    def peers(r):
        ps = [q for q in fam[r["family"]] if q["tx"] != r["tx"]]
        return len(ps), sum(q["label"] != r["label"] for q in ps)
    safe = [r for r in wrong if r["d"] == 0 and r["abstain"] == 0 and r["round"] == 0 and peers(r)[0] > 0 and peers(r)[1] == 0]
    chk("C3 safe-looking wrong rounds", len(safe), summ["C3"]["rounds"])
    chk("C3 flipped", sum(V[("flip", r["family"])]["label"] != r["label"] for r in safe), summ["C3"]["flipped"])

    # C4, own post-stratified estimator
    legal = [r for r in acc if r["source"] in ("jvs", "odsec")]
    items = [json.loads(l) for l in open(os.path.join(I, "jvs_items.jsonl"))]
    stratum = {it["id"]: ("W" if it["id"] in W else it["gold"]) for it in items}
    pop = defaultdict(int)
    obs = defaultdict(int)
    for it in items:
        pop[stratum[it["id"]]] += 1
    for i in W + R:
        obs[stratum[i]] += 1
    num = fin = err = 0.0
    for r in legal:
        if ("flip", r["family"]) not in V:
            continue
        w = pop[stratum[r["family"]]] / obs[stratum[r["family"]]]
        f = int(r["label"] in ("yes", "no") and V[("flip", r["family"])]["label"] == r["label"])
        num += w
        fin += w * f
        err += w * f * r["err"]
    chk("C4 coverage", fin / num, summ["C4"]["coverage"])
    chk("C4 finalized error", err / fin if fin else None, summ["C4"]["error_finalized"])

    # noise floor
    nz = pre["sets"]["noise_R"]
    chk("noise floor moved", sum(V[("noise", i)]["label"] != ref[i] for i in nz), summ["controls"]["noise_moved"])

    # AUROC gain, scipy Mann-Whitney
    S = 1_000_000
    smp = [r for r in legal if ("flip", r["family"]) in V]

    def m1(r):
        k, j = peers(r)
        v = r["d"] * S // (r["a"] + r["d"])
        return min(S, 2 * v + (j * S // k if k else 150_000) + 300_000 * r["abstain"] + 200_000 * (r["round"] > 0))

    def au(sc):
        pos = [s for s, r in zip(sc, smp) if r["err"]]
        neg = [s for s, r in zip(sc, smp) if not r["err"]]
        return ss.mannwhitneyu(pos, neg).statistic / (len(pos) * len(neg))
    a0 = au([m1(r) for r in smp])
    a1 = au([m1(r) + S * int(fl("flip", r["family"])) for r in smp])
    chk("AUROC M1 (scipy)", float(a0), summ["controls"]["auroc_M1"])
    chk("AUROC gain (scipy)", float(a1 - a0), summ["controls"]["auroc_gain"])

    # neutral arm
    chk("neutral: W moved", sum(fl("neutral", i) for i in W), summ["controls"]["neutral_W_moved"])
    chk("neutral: W undetermined", sum(V[("neutral", i)]["label"] == "undetermined" for i in W), summ["controls"]["neutral_W_undetermined"])

    # C6 from the gate receipts and per-transaction decisions
    per = [(V[("flip", i)]["decision"], "finalize" if V[("flip", i)]["prior"] in ("yes", "no") and
            V[("flip", i)]["label"] == V[("flip", i)]["prior"] else "abstain")
           for i in W + R if V[("flip", i)]["label"] != "no_consensus"]
    chk("C6 per-transaction decisions identical", sum(a == b for a, b in per), summ["C6"]["per_tx_identical"])
    gbits = 0
    for g in gates:
        lines = [ln.split(" ") for ln in g["text"].split("\n")[1:] if ln]
        mine = "".join("1" if a in ("yes", "no") and a == b else "0" for a, b in lines)
        gbits += sum(x == y for x, y in zip(mine, (g["value"] or {}).get("bits", ""))) if g["ok"] else 0
    chk("C6 gate bits identical (receipts)", gbits, summ["C6"]["gate_bits_identical"])

    rep = {"checks": checks, "agree": sum(c["agree"] for c in checks), "total": len(checks)}
    json.dump(rep, open(os.path.join(D, "verify_report.json"), "w"), indent=1, default=str)
    print("verify: %d of %d checks agree" % (rep["agree"], rep["total"]))
    for c in checks:
        if not c["agree"]:
            print("  DISAGREE", c)
    return 0 if rep["agree"] == rep["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
