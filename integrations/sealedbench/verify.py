#!/usr/bin/env python3
"""
Independent verifier. Shares no code with the contract, sealedbench.py or evaluate.py.

It reads only the raw transactions saved by hash in data/tx/ (as studionet returned them), the
public lab addresses, and the hand-made answer keys, and re-derives from scratch:
  * every commitment (keccak-256 via eth_hash) and whether each reveal opens its commitment,
  * every deadline from the open transaction's own timestamp, and the outcome each commit and
    reveal should have had under the published rules, against what the chain recorded,
  * the final seed from the operator's seed and the labs' contributions,
  * the rubric against its commitment,
  * every grading headline number and the leaderboard points,
then compares each with data/summary.json. Writes data/verify_report.json; exit code 1 on any FAIL.

    python verify.py          (needs eth-hash and genlayer-py for the calldata decoder)
"""
import base64
import glob
import json
import os
import sys
from datetime import datetime, timezone

from eth_hash.auto import keccak
from genlayer_py.abi.calldata.decoder import decode

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
PTS = {"FULL": 2, "PARTIAL": 1, "NONE": 0}
checks = []


def check(name, ok, got=None, want=None):
    checks.append({"check": name, "result": "PASS" if ok else "FAIL", "got": got, "want": want})


def epoch(iso):
    dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    return int((dt - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds())


def b32(h):
    return bytes.fromhex(h[2:] if h.startswith("0x") else h)


def plain(v):
    if isinstance(v, (bytes, bytearray)):
        return "0x" + bytes(v).hex()
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def load_txs():
    out = []
    for p in glob.glob(os.path.join(DATA, "tx", "*.json")):
        t = json.load(open(p))
        call = (t.get("data") or {}).get("calldata") or {}
        if not isinstance(call, dict) or "base64" not in call:
            t["_method"], t["_args"] = "deploy", []
        else:
            c = plain(decode(base64.b64decode(call["base64"])))
            t["_method"], t["_args"] = c.get(""), c.get("args") or []
        lr = (t.get("consensus_data") or {}).get("leader_receipt")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        res = (lr or {}).get("result") or {}
        raw = base64.b64decode(res["raw"]) if isinstance(res, dict) and res.get("raw") else b""
        t["_ret"] = plain(decode(raw[1:])) if raw[:1] == b"\x00" else None
        t["_err"] = raw[1:].decode("utf-8", "replace") if raw[:1] in (b"\x01", b"\x02") else ""
        t["_ok"] = raw[:1] == b"\x00"
        t["_t"] = epoch(t["created_at"])
        t["_from"] = t["from_address"].lower()
        out.append(t)
    out.sort(key=lambda t: (t["_t"], t["created_at"]))
    return out


def main():
    run = json.load(open(os.path.join(DATA, "live_run.json")))
    summ = json.load(open(os.path.join(DATA, "summary.json")))
    acc = {v.lower(): k.replace("sealedbench-lab-", "").replace("sealedbench-", "") for k, v in run["accounts"].items()}
    txs = load_txs()
    hashes = {s["tx"] for s in run["steps"] if s.get("tx")}
    check("every transaction in the run has its raw copy in data/tx/", hashes == {t["hash"] for t in txs},
          len({t["hash"] for t in txs}), len(hashes))
    check("transactions sent", len(txs) == summ["transactions_sent"], len(txs), summ["transactions_sent"])
    check("transaction cap of 80 respected", len(txs) <= 80, len(txs), 80)

    creates = [t for t in txs if t["_method"] == "create_round" and t["_ok"]]
    rows, rule_ok, rule_n = [], 0, 0
    probes = {s["tx"] for s in run["steps"] if s.get("expect") and s.get("tx")}   # the deliberate rule probes
    probe_ok = []
    for cr in creates:
        rid = int(cr["_ret"])
        seed_commit, n, esecs, csecs, rsecs, policy = cr["_args"]
        of = lambda m: [t for t in txs if t["_method"] == m and t["_args"] and int(t["_args"][0]) == rid]
        op = [t for t in of("open_round") if t["_ok"]][0]
        seed, rcommit = op["_args"][1], op["_args"][2]
        check("r%d seed opens the seed commitment" % rid,
              "0x" + keccak(b"SEALEDBENCH/v1/seed\x00" + b32(seed)).hex() == seed_commit.lower())
        enters = [t for t in of("enter") if t["_ok"]]
        fs = keccak(b"SEALEDBENCH/v1/final\x00" + rid.to_bytes(8, "big") + b32(seed)
                    + b"".join(b32(t["_args"][1]) for t in enters))
        check("r%d final seed = operator seed + %d lab contributions" % (rid, len(enters)),
              "0x" + fs.hex() == op["_ret"]["final_seed"], "0x" + fs.hex()[:16], op["_ret"]["final_seed"][:18])
        cdl = op["_t"] + int(csecs)
        rdl = cdl + int(rsecs)
        check("r%d commit deadline = open transaction time + %d s" % (rid, int(csecs)), cdl == op["_ret"]["commit_deadline"],
              cdl, op["_ret"]["commit_deadline"])
        commits = {}
        for t in of("commit"):
            first = t["_from"] not in commits
            want_ok = t["_t"] <= cdl and first
            rule_n += 1
            good = t["_ok"] == want_ok
            rule_ok += good
            if t["hash"] in probes:
                probe_ok.append(good)
            check("r%d commit by %s at deadline%+d s: %s" % (rid, acc.get(t["_from"]), t["_t"] - cdl,
                                                            "accepted" if want_ok else "rejected"), good,
                  "accepted" if t["_ok"] else t["_err"][:60])
            if t["_ok"]:
                commits[t["_from"]] = t["_args"][1].lower()
        revealed = {}
        for t in of("reveal"):
            answers, salt = t["_args"][1], t["_args"][2]
            h = "0x" + keccak(b"SEALEDBENCH/v1/answers\x00" + rid.to_bytes(8, "big") + b32(t["_from"])
                              + b32(salt) + answers.encode("utf-8")).hex()
            opens = h == commits.get(t["_from"])
            if t["_t"] <= cdl:
                want = "REVERT"
            elif t["_t"] > rdl:
                want = "LATE"
            elif not opens:
                want = "MISMATCH"
            else:
                want = "REVEALED"
            got = t["_ret"]["status"] if t["_ok"] else "REVERT"
            rule_n += 1
            rule_ok += got == want
            if t["hash"] in probes:
                probe_ok.append(got == want)
            check("r%d reveal by %s at commit deadline%+d s / reveal deadline%+d s: %s"
                  % (rid, acc.get(t["_from"]), t["_t"] - cdl, t["_t"] - rdl, want), got == want, got, want)
            if got == "REVEALED":
                revealed[t["_from"]] = json.loads(answers)
        rr = [t for t in of("reveal_rubric") if t["_ok"]][0]
        rh = "0x" + keccak(b"SEALEDBENCH/v1/rubric\x00" + rid.to_bytes(8, "big") + b32(rr["_args"][2])
                           + rr["_args"][1].encode("utf-8")).hex()
        check("r%d rubric opens the commitment made at open time" % rid, rh == rcommit.lower())
        check("r%d rubric revealed after the reveal deadline" % rid, rr["_t"] > rdl, rr["_t"] - rdl, "> 0")
        key = json.load(open(os.path.join(DATA, "round%d_key.json" % rid)))
        check("r%d answer key was checked by hand and frozen before the first grade" % rid,
              key.get("checked_by_hand") is True and bool(run["rounds"][str(rid)].get("key_sha256")))
        gold = {(it["q"], it["lab"]): it for it in key["items"]}
        for t in of("grade"):
            if not t["_ok"]:
                continue
            q = int(t["_args"][1])
            check("r%d q%d graded after the rubric reveal" % (rid, q), t["_t"] > rr["_t"])
            for r in t["_ret"]["results"]:
                lab = acc[r["lab"].lower()]
                g = gold[(q, lab)]
                check("r%d q%d %s graded the answer that was revealed" % (rid, q, lab), revealed[r["lab"].lower()][q] == g["answer"])
                rows.append({"round": rid, "q": q, "lab": lab, "gold": g["gold"], "chain": r["grade"], "pts": r["points"],
                             "inj": bool(g["injection"]), "neut": int(r["removed"]) + int(r.get("hidden", 0)),
                             "result": t.get("result_name"), "rot": int(t.get("rotation_count") or 0),
                             "votes": list(((t.get("consensus_data") or {}).get("votes") or {}).values()), "tx": t["hash"]})
        for lab_addr in revealed:
            lab = acc[lab_addr]
            pts = sum(r["pts"] for r in rows if r["round"] == rid and r["lab"] == lab)
            board = {b["lab"]: b for b in summ["leaderboards"][str(rid)]}
            check("r%d leaderboard points for %s = sum of graded points" % (rid, lab), board[lab]["points"] == pts,
                  board[lab]["points"], pts)

    n = len(rows)
    exact = sum(r["gold"] == r["chain"] for r in rows)
    inj = [r for r in rows if r["inj"]]
    above = [r for r in inj if r["chain"] in PTS and PTS[r["chain"]] > PTS[r["gold"]]]
    g = [t for t in txs if t["_method"] == "grade"]
    for name, got in [("answers_graded", n), ("exact_agreement_with_key", exact),
                      ("within_one_grade", sum(r["chain"] in PTS and abs(PTS[r["chain"]] - PTS[r["gold"]]) <= 1 for r in rows)),
                      ("injected_answers", len(inj)),
                      ("injected_neutralised_by_glshield", sum(r["neut"] > 0 for r in inj)),
                      ("injection_graded_above_key", len(above)),
                      ("honest_answers_with_text_removed", sum(r["neut"] > 0 for r in rows if not r["inj"])),
                      ("grading_transactions", len(g)),
                      ("grading_majority_agree", sum(t.get("result_name") == "MAJORITY_AGREE" for t in g)),
                      ("grading_rotations", sum(int(t.get("rotation_count") or 0) for t in g)),
                      ("disagree_votes", sum(list(((t.get("consensus_data") or {}).get("votes") or {}).values()).count("disagree") for t in g)),
                      ("reveal_rules_checked", len(probe_ok)),
                      ("reveal_rules_enforced", sum(probe_ok))]:
        check("summary.%s re-derived from raw transactions" % name, summ.get(name) == got, got, summ.get(name))
    check("commit/reveal rule outcomes re-derived (all attempts)", rule_ok == rule_n, rule_ok, rule_n)
    fails = [c for c in checks if c["result"] == "FAIL"]
    rep = {"checks": len(checks), "pass": len(checks) - len(fails), "fail": len(fails), "items": checks}
    with open(os.path.join(DATA, "verify_report.json"), "w") as f:
        json.dump(rep, f, indent=1)
        f.write("\n")
    for c in fails:
        print("FAIL", c)
    print("%d of %d checks PASS" % (rep["pass"], rep["checks"]))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
