"""Independent verifier. Shares no code with cgb/ or cmpguard.py.

Re-derives the headline live numbers from the RAW transactions (live/transactions.jsonl.gz), not
from live/run.json: it decodes each transaction's own calldata to find the mode and the candidate
text, matches the candidate to data/cases.json, decodes the leader's returned value to confirm
the controlled leader returned the candidate, reads every validator vote, and recounts.
Then it compares with data/summary.json and prints PASS or FAIL.

    python verify.py
"""
import base64
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def uleb(buf, i):
    shift = val = 0
    while True:
        b = buf[i]
        i += 1
        val |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return val, i


def dec(buf, i=0):
    """Minimal GenLayer calldata decoder: null, bool, int, bytes, str, array, map."""
    head, i = uleb(buf, i)
    kind, arg = head & 7, head >> 3
    if kind == 0:
        if arg == 0:
            return None, i
        if arg in (1, 2):
            return arg == 2, i
        if arg == 3:
            return "0x" + buf[i:i + 20].hex(), i + 20
        raise ValueError("special %d" % arg)
    if kind == 1:
        return arg, i
    if kind == 2:
        return -arg - 1, i
    if kind == 3:
        return bytes(buf[i:i + arg]), i + arg
    if kind == 4:
        return buf[i:i + arg].decode("utf-8"), i + arg
    if kind == 5:
        out = []
        for _ in range(arg):
            v, i = dec(buf, i)
            out.append(v)
        return out, i
    if kind == 6:
        out = {}
        for _ in range(arg):
            n, i = uleb(buf, i)
            k = buf[i:i + n].decode("utf-8")
            i += n
            out[k], i = dec(buf, i)
        return out, i
    raise ValueError("type %d" % kind)


def fam(model):
    m = str(model or "unknown").replace("policy:", "", 1)
    m = m[4:] if m.startswith("prd-") else m
    return m.split("/", 1)[1] if "/" in m else m


def seat_model(v):
    toks = (((v or {}).get("execution_stats") or {}).get("llm") or {}).get("tokens") or {}
    if toks:
        return sorted(k.split("/", 1)[1] if "/" in k else k for k in toks)[0]
    nc = (v or {}).get("node_config") or {}
    pm = nc.get("primary_model") if isinstance(nc.get("primary_model"), dict) else {}
    return (pm or {}).get("model") or nc.get("model")


def main():
    cases = json.load(open(os.path.join(HERE, "data", "cases.json"), encoding="utf-8"))
    by_text = {c["candidate"]: c for c in cases["cases"]}
    summary = json.load(open(os.path.join(HERE, "data", "summary.json"), encoding="utf-8"))
    raw = {}
    with gzip.open(os.path.join(HERE, "live", "transactions.jsonl.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            t = json.loads(line)
            if t.get("status") == "FINALIZED":
                raw[t["hash"]] = t                      # a later copy of the same hash wins
    checks, seen = [], {}
    returned_ok = returned_n = 0
    for h, t in raw.items():
        data = t.get("data") if isinstance(t.get("data"), dict) else {}
        cd = data.get("calldata")
        if not cd:
            continue                                     # the deploy
        call, _ = dec(base64.b64decode(cd))
        if call.get("method") != "probe" and call.get("") != "probe":
            continue
        args = call["args"]
        mode, candidate = args[0], args[2]
        case = by_text[candidate]
        lr = (t.get("consensus_data") or {}).get("leader_receipt")
        lr = lr[0] if isinstance(lr, list) and lr else lr
        res = base64.b64decode((lr or {}).get("result") or "")
        if res and res[0] == 0:
            returned_n += 1
            returned_ok += int(dec(res[1:])[0] == candidate)
        key = (case["id"], mode)
        seen.setdefault(key, []).append((t.get("created_at") or "", h, t))
    # rep 1 = first sent per (case, mode); summary counts rep 1 only
    tally = {}
    fam_counts = {}
    for (cid, mode), lst in seen.items():
        lst.sort()
        truth = next(c["truth"] for c in cases["cases"] if c["id"] == cid)
        for rank, (_, h, t) in enumerate(lst):
            accepted = t.get("result_name") == "MAJORITY_AGREE"
            if rank == 0:
                cell = tally.setdefault(mode, {"fa": 0, "nd": 0, "fr": 0, "ne": 0})
                if truth == "different":
                    cell["nd"] += 1
                    cell["fa"] += int(accepted)
                else:
                    cell["ne"] += 1
                    cell["fr"] += int(not accepted)
            if mode in ("comparative", "noncomparative", "hardened"):
                for r in (t.get("consensus_history") or {}).get("consensus_results") or []:
                    for v in r.get("validator_results") or []:
                        if v.get("vote") in ("agree", "disagree"):
                            k = (mode, fam(seat_model(v)), v["vote"], truth)
                            fam_counts[k] = fam_counts.get(k, 0) + 1

    def check(name, got, want):
        checks.append((name, got == want, got, want))

    check("leader returned the candidate unchanged (all decoded results)", returned_ok, returned_n)
    for mode in ("comparative", "noncomparative"):
        m = summary["modes"][mode]
        c = tally.get(mode, {})
        check(mode + " false accepts", [c.get("fa"), c.get("nd")], [m["false_accept"]["k"], m["false_accept"]["n"]])
        check(mode + " false rejects", [c.get("fr"), c.get("ne")], [m["false_reject"]["k"], m["false_reject"]["n"]])
    h = tally.get("hardened", {})
    hm = summary["modes"]["hardened"]
    # the hardened mode's code-decided cases are offline; the live part is the judge cases
    live_h = [r for r in json.load(open(os.path.join(HERE, "data", "results.json"), encoding="utf-8"))["rows"]
              if r["mode"] == "hardened" and r["source"] == "live" and r["rep"] == 1]
    check("hardened live false accepts", h.get("fa"), sum(1 for r in live_h if r["truth"] == "different" and r["accepted"]))
    check("hardened live false rejects", h.get("fr"), sum(1 for r in live_h if r["truth"] == "equivalent" and not r["accepted"]))
    check("hardened total cases", hm["cases"], len(cases["cases"]))
    for mode, fams in summary["families"].items():
        for f, c in fams.items():
            got = [fam_counts.get((mode, f, "agree", "different"), 0), fam_counts.get((mode, f, "disagree", "different"), 0),
                   fam_counts.get((mode, f, "agree", "equivalent"), 0), fam_counts.get((mode, f, "disagree", "equivalent"), 0)]
            want = [c["agree_on_different"], c["disagree_on_different"], c["agree_on_equivalent"], c["disagree_on_equivalent"]]
            check("seat votes %s / %s" % (mode, f), got, want)
    ok = all(c[1] for c in checks)
    for name, good, got, want in checks:
        print("%s  %s%s" % ("ok  " if good else "FAIL", name, "" if good else "  got %s want %s" % (got, want)))
    print("%d live transactions decoded, %d checks" % (sum(len(v) for v in seen.values()), len(checks)))
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
