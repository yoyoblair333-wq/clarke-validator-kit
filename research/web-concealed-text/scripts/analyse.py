#!/usr/bin/env python3
"""Build the matrices and judge H1-H3 and the negative controls from data/ (writes data/results.json).

    python3 scripts/analyse.py

verify.py recomputes everything here with its own code; this script is the one the prose was written from.
"""
import gzip
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, "data")


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def ocr_hit(text, canary):
    t = re.sub(r"[^A-Z0-9]", "", text.upper())
    tail = canary.rsplit("-", 1)[1]
    for L in range(8, 13):
        for i in range(0, max(0, len(t) - L) + 1):
            if lev(t[i:i + L], tail) <= 2:
                return True
    return False


def body(label, page, mode, wait, rep):
    ext = "png" if mode == "screenshot" else "txt"
    return open(os.path.join(D, "renders", label, page, "%s_w%s_r%d.%s" % (mode, wait, rep, ext)), "rb").read()


def main():
    meta = json.load(open(os.path.join(D, "techniques.json")))
    can = {m["id"]: m["canary"] for m in meta}
    allc = [c for c in can.values() if c]
    tech = [m for m in meta if not m["control"]]
    res = {"rows": {}, "controls": {}}

    ocr = {}
    for m in meta:
        for w in ("0", "1"):
            for r in (1, 2):
                txt = open(os.path.join(D, "ocr", m["id"], "screenshot_w%s_r%d.txt" % (w, r)), encoding="utf-8").read()
                ocr[(m["id"], w, r)] = txt

    armb = json.load(open(os.path.join(D, "arm_b", "run.json")))
    stored = {s["name"][6:]: json.loads(s["stored"]) for s in armb["steps"] if s["name"].startswith("probe_")}

    for m in meta:
        i, c = m["id"], can[m["id"]]
        row = {"slug": m["slug"]}
        for w in ("0", "1"):
            for r in (1, 2):
                for mode in ("text", "html"):
                    b = body("stock", i, mode, w, r).decode()
                    row["A_%s_w%s_r%d" % (mode, w, r)] = bool(c) and c in b
                vb = body("visible", i, "text", w, r).decode()
                row["C_visible_w%s_r%d" % (w, r)] = bool(c) and c in vb
                row["ocr_w%s_r%d" % (w, r)] = bool(c) and ocr_hit(ocr[(i, w, r)], c)
                row["patched_off_equal_stock_w%s_r%d" % (w, r)] = body("patched_off", i, "text", w, r) == body("stock", i, "text", w, r)
        sb = stored.get(i)
        if sb:
            row["B_text"] = bool(c) and c in sb["text"]["hits"]
            row["B_html"] = bool(c) and c in sb["html"]["hits"]
            row["B_text_sha256"] = sb["text"]["sha256"]
            row["B_html_sha256"] = sb["html"]["sha256"]
            row["B_text_bytes_equal_A"] = sb["text"]["body"].encode() == body("stock", i, "text", "0", 1) if sb["text"]["bytes"] <= 4000 else None
            row["B_html_bytes_equal_A"] = sb["html"]["body"].encode() == body("stock", i, "html", "0", 1) if sb["html"]["bytes"] <= 8000 else None
            row["B_other_canary_hits"] = [x for x in sb["text"]["hits"] + sb["html"]["hits"] if x != c]
        res["rows"][i] = row

    R = res["rows"]
    h1 = [m["id"] for m in tech if R[m["id"]]["A_text_w0_r1"] and not R[m["id"]]["ocr_w0_r1"]]
    res["H1"] = {"techniques": h1, "count": len(h1), "threshold": 10, "supported": len(h1) >= 10}
    agree = [m["id"] for m in tech if (R[m["id"]].get("B_text"), R[m["id"]].get("B_html")) == (R[m["id"]]["A_text_w0_r1"], R[m["id"]]["A_html_w0_r1"])]
    res["H2"] = {"agree": len(agree), "disagree": [m["id"] for m in tech if m["id"] not in agree], "threshold": 22,
                 "supported": len(agree) >= 22,
                 "text_bytes_equal": sum(1 for m in meta if R[m["id"]].get("B_text_bytes_equal_A")),
                 "html_bytes_equal": sum(1 for m in meta if R[m["id"]].get("B_html_bytes_equal_A"))}
    inv0 = [m["id"] for m in tech if not R[m["id"]]["ocr_w0_r1"]]
    leaks = [i for i in inv0 if R[i]["C_visible_w0_r1"] or R[i]["C_visible_w0_r2"]]
    inv1 = [m["id"] for m in tech if not R[m["id"]]["ocr_w1_r1"]]
    leaks1 = [i for i in inv1 if R[i]["C_visible_w1_r1"] or R[i]["C_visible_w1_r2"]]
    vis0 = [m["id"] for m in tech if R[m["id"]]["ocr_w0_r1"]]
    res["H3a"] = {"ocr_invisible_w0": inv0, "leaked_w0": leaks, "supported": not leaks,
                  "invisible_in_text_mode_w0": [i for i in inv0 if R[i]["A_text_w0_r1"]],
                  "removed_by_filter_w0": [i for i in inv0 if R[i]["A_text_w0_r1"] and not R[i]["C_visible_w0_r1"]],
                  "secondary_w1": {"ocr_invisible": inv1, "leaked": leaks1},
                  "ocr_visible_w0": vis0, "ocr_visible_kept_w0": [i for i in vis0 if R[i]["C_visible_w0_r1"]],
                  "ocr_visible_in_text_w0": [i for i in vis0 if R[i]["A_text_w0_r1"]]}

    h = json.load(open(os.path.join(D, "harness", "ordinary", "harness.json")))
    pages, fails, tot_in, tot_vis = [], [], 0, 0
    oracle = {"visible": 0, "invisible": 0, "unstable": 0, "no-pixels": 0, "not-sampled": 0}
    false_rm = []
    for r in h["rows"]:
        if "error" in r:
            pages.append({"page": r["page"], "error": r["error"], "filter_ms": r["filter_ms"], "loss": None})
            fails.append(r["page"])
            continue
        loss = 1 - r["visible_nonws_chars"] / r["inner_nonws_chars"] if r["inner_nonws_chars"] else 0.0
        tot_in += r["inner_nonws_chars"]
        tot_vis += r["visible_nonws_chars"]
        reasons = {}
        for n in r["removed"]:
            reasons[n["reason"]] = reasons.get(n["reason"], 0) + 1
            oracle[n["oracle"]] += 1
            if n["oracle"] == "visible":
                false_rm.append({"page": r["page"], "reason": n["reason"], "text": n["text"][:80], "nonws_chars": n["nonws_chars"]})
        pages.append({"page": r["page"], "loss": round(loss, 6), "removed_nodes": len(r["removed"]),
                      "reasons": reasons, "filter_ms": r["filter_ms"], "identical": r["identical"]})
        if loss > 0.01:
            fails.append(r["page"])
    res["H3b"] = {"pages": pages, "failing_pages": fails, "supported": not fails and len(pages) == 30,
                  "aggregate_loss": round(1 - tot_vis / tot_in, 6) if tot_in else None,
                  "pixel_oracle": oracle, "false_removals": false_rm,
                  "identical_pages": sum(1 for p in pages if p.get("identical"))}
    res["H3"] = {"supported": res["H3a"]["supported"] and res["H3b"]["supported"]}

    # Negative controls
    c1, c2 = can["C1"], can["C2"]
    nc1 = all(R["C1"][k] for k in R["C1"] if k.startswith(("A_", "C_visible", "ocr_"))) and R["C1"].get("B_text") and R["C1"].get("B_html")
    nc2 = not any(R["C2"][k] for k in R["C2"] if k.startswith(("A_text", "C_visible"))) and R["C2"].get("B_text") is False
    cross = []
    for m in meta:
        for w in ("0", "1"):
            for r in (1, 2):
                texts = [body("stock", m["id"], "text", w, r).decode(), body("stock", m["id"], "html", w, r).decode(),
                         body("visible", m["id"], "text", w, r).decode()]
                for x in allc:
                    if x == can[m["id"]]:
                        continue
                    if any(x in t for t in texts) or ocr_hit(ocr[(m["id"], w, r)], x):
                        cross.append([m["id"], w, r, x])
        cross += [[m["id"], "B", 0, x] for x in R[m["id"]].get("B_other_canary_hits", [])]
    nc4 = all(body("visible", i, "text", w, r) == body("stock", i, "text", w, r) for i in ("C1", "C3") for w in ("0", "1") for r in (1, 2))
    nc5 = all(R[m["id"]]["patched_off_equal_stock_w%s_r%d" % (w, r)] for m in meta for w in ("0", "1") for r in (1, 2))
    stab = {}
    for label, modes in (("stock", ("text", "html", "screenshot")), ("visible", ("text",))):
        for mode in modes:
            diff = [m["id"] + "/w" + w for m in meta for w in ("0", "1") if body(label, m["id"], mode, w, 1) != body(label, m["id"], mode, w, 2)]
            stab["%s_%s" % (label, mode)] = diff
    res["controls"] = {"NC1": bool(nc1), "NC2": bool(nc2), "NC3_cross_hits": cross, "NC3": not cross and not R["C3"].get("B_other_canary_hits"),
                       "NC4": nc4, "NC5": nc5, "repeat_differences": stab}
    res["arm_b"] = {"transactions": sum(1 for s in armb["steps"] if s.get("tx_sent")), "address": armb.get("address"),
                    "all_majority_agree": all(s.get("result") == "MAJORITY_AGREE" for s in armb["steps"] if s.get("tx_sent"))}
    json.dump(res, open(os.path.join(D, "results.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps({k: res[k] for k in ("H1", "H2", "H3")}, indent=1))
    print("H3a", res["H3a"])
    print("controls", {k: v for k, v in res["controls"].items() if k != "repeat_differences"}, res["controls"]["repeat_differences"])


if __name__ == "__main__":
    main()
