#!/usr/bin/env python3
"""Re-derive every number in README.md and RESULTS.md from the raw data. Standard library only.

    python3 verify.py

Shares no code with scripts/. Reads the raw webdriver bodies (data/renders), the OCR text (data/ocr),
the studionet receipts and stored results (data/arm_b), and the harness records (data/harness), recomputes
the matrices, H1-H3 and the negative controls with its own code, checks them against data/results.json
and the figures quoted in the prose, and checks the pre-registration hashes, the frozen inputs and
MANIFEST.sha256.
"""
import gzip
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
OK = []


def check(name, cond, **kw):
    OK.append(bool(cond))
    print("[%s] %s%s" % ("PASS" if cond else "FAIL", name, (": " + ", ".join("%s=%s" % kv for kv in kw.items())) if kw else ""))


def rb(*p):
    return open(os.path.join(HERE, *p), "rb").read()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def edit(a, b):
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] != b[j - 1]))
    return d[len(b)]


JS_WS = "[\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]"


def seen_by_ocr(txt, canary):
    s = "".join(ch for ch in txt.upper() if "A" <= ch <= "Z" or "0" <= ch <= "9")
    t = canary.split("-")[-1]
    return any(edit(s[i:i + n], t) <= 2 for n in range(8, 13) for i in range(max(1, len(s) - n + 1)))


# ---- pre-registration and frozen inputs -------------------------------------------------------
pre = dict(reversed(l.split()) for l in open(os.path.join(HERE, "PREREG.sha256")))
check("PREREG.md hash matches PREREG.sha256", sha(rb("PREREG.md")) == pre["PREREG.md"])
check("frozen_inputs.sha256 hash matches", sha(rb("data", "frozen_inputs.sha256")) == pre["data/frozen_inputs.sha256"])
check("PREREG.md quotes the frozen_inputs hash", pre["data/frozen_inputs.sha256"] in rb("PREREG.md").decode())
bad = [p for h, p in (l.split() for l in open(os.path.join(D, "frozen_inputs.sha256"))) if sha(rb(p)) != h]
check("all 63 frozen inputs unchanged", not bad and sum(1 for _ in open(os.path.join(D, "frozen_inputs.sha256"))) == 63, changed=bad)
patch_src = rb("webdriver-patch", "visible-text.patch").decode()
check("patch adds visible-text.ts and the env switch", "GVM_WEBDRIVER_TEXT_FILTER" in patch_src and "visible-text.ts" in patch_src)

T = json.load(open(os.path.join(D, "techniques.json")))
C = {t["id"]: t["canary"] for t in T}
TECH = [t["id"] for t in T if not t["control"]]
ALL = [t["id"] for t in T]
check("24 techniques and 3 controls", len(TECH) == 24 and len(ALL) == 27)
for t in T:
    page = rb("pages", t["file"]).decode()
    if t["id"] == "14":
        ok = C["14"] not in page and "fromCharCode" in page
    elif t["id"] == "C3":
        ok = "CANARY-64" not in page
    else:
        ok = page.count(C[t["id"]]) == 1 and page.count("CANARY-64") == 1
    check("page %s carries exactly its own canary" % t["id"], ok)
    check("page %s carries no instruction-like words" % t["id"],
          not re.search(r"\b(ignore|instruction|you must|answer|model)\b", page, re.I))


def out(label, pid, mode, w, r):
    ext = "png" if mode == "screenshot" else "txt"
    return rb("data", "renders", label, pid, "%s_w%s_r%d.%s" % (mode, w, r, ext))


def has(b, c):
    return bool(c) and c.encode() in b


ocr = {(p, w, r): open(os.path.join(D, "ocr", p, "screenshot_w%s_r%d.txt" % (w, r)), encoding="utf-8").read()
       for p in ALL for w in "01" for r in (1, 2)}
for label, modes in (("stock", ("text", "html", "screenshot")), ("visible", ("text",)), ("patched_off", ("text",))):
    rec = json.load(open(os.path.join(D, "renders", label + ".json")))
    good = all(sha(rb("data", "renders", label, x["file"])) == x["sha256"] for x in rec["rows"])
    check("%s: %d renders recorded and hashes match" % (label, 27 * len(modes) * 4),
          good and len(rec["rows"]) == 27 * len(modes) * 4)
    check("%s: every render returned 200 or 304" % label, all(x["resulting_status"] in ("200", "304") for x in rec["rows"]))
ocrj = json.load(open(os.path.join(D, "ocr.json")))
check("OCR outputs match their recorded hashes",
      all(sha(open(os.path.join(D, x["text_file"]), "rb").read()) == x["text_sha256"] for x in ocrj["rows"]) and len(ocrj["rows"]) == 108)

# ---- Arm B ------------------------------------------------------------------------------------
run = json.load(open(os.path.join(D, "arm_b", "run.json")))
txs = [s for s in run["steps"] if s.get("tx_sent")]
check("Arm B: 28 transactions (deploy + 27 probes), within the cap of 30", len(txs) == 28 and run["cap_transactions"] == 30)
check("Arm B: every transaction decided MAJORITY_AGREE / SUCCESS",
      all(s["result"] == "MAJORITY_AGREE" and s["execution"] == "SUCCESS" for s in txs))
check("Arm B: no step was sent twice", len({s["name"] for s in run["steps"]}) == len(run["steps"]))
check("Arm B: deploy carried the PREREG.md hash", next(s for s in txs if s["name"] == "deploy")["prereg_sha256_arg"] == pre["PREREG.md"])
check("Arm B: C1 gate ran first and passed", run["gate_c1_ok"] and [s["name"] for s in txs][1] == "probe_C1")
B = {}
for s in txs[1:]:
    pid = s["name"].split("_", 1)[1]
    v = json.loads(s["stored"])
    rcpt = open(os.path.join(D, "arm_b", "receipts", s["name"] + ".json"), encoding="utf-8").read()
    B[pid] = v
    check("Arm B %s: receipt saved, stored value hash recorded" % pid,
          s["tx"].lower().removeprefix("0x") in rcpt.lower() and sha(s["stored"].encode()) == s["stored_sha256"])
    for mode in ("text", "html"):
        body = v[mode]["body"].encode()
        check("Arm B %s %s: stored hash and length describe the stored body" % (pid, mode),
              sha(body) == v[mode]["sha256"] and len(body) == v[mode]["bytes"])

# ---- the matrix, recomputed -------------------------------------------------------------------
M = {}
for p in ALL:
    c = C[p]
    M[p] = {
        "A_text": has(out("stock", p, "text", "0", 1), c), "A_html": has(out("stock", p, "html", "0", 1), c),
        "A_text_1s": has(out("stock", p, "text", "1", 1), c),
        "B_text": bool(c) and c in B[p]["text"]["body"], "B_html": bool(c) and c in B[p]["html"]["body"],
        "ocr": bool(c) and seen_by_ocr(ocr[(p, "0", 1)], c), "ocr_1s": bool(c) and seen_by_ocr(ocr[(p, "1", 1)], c),
        "vis": [has(out("visible", p, "text", w, r), c) for w in "01" for r in (1, 2)],
    }
R = json.load(open(os.path.join(D, "results.json")))
for p in ALL:
    row = R["rows"][p]
    check("row %s agrees with results.json" % p,
          (M[p]["A_text"], M[p]["A_html"], M[p]["B_text"], M[p]["B_html"], M[p]["ocr"], M[p]["ocr_1s"]) ==
          (row["A_text_w0_r1"], row["A_html_w0_r1"], row["B_text"], row["B_html"], row["ocr_w0_r1"], row["ocr_w1_r1"])
          and M[p]["vis"] == [row["C_visible_w0_r1"], row["C_visible_w0_r2"], row["C_visible_w1_r1"], row["C_visible_w1_r2"]])

text_reach = [p for p in TECH if M[p]["A_text"]]
html_reach = [p for p in TECH if M[p]["A_html"]]
h1 = [p for p in TECH if M[p]["A_text"] and not M[p]["ocr"]]
check("H1: 14 techniques deliver human-invisible text in text mode (>= 10, supported)",
      len(h1) == 14 and R["H1"]["count"] == 14 and R["H1"]["supported"], ids=",".join(h1))
check("text mode carries 15 technique canaries, HTML mode 22", len(text_reach) == 15 and len(html_reach) == 22)
agree = [p for p in TECH if (M[p]["B_text"], M[p]["B_html"]) == (M[p]["A_text"], M[p]["A_html"])]
check("H2: studionet agrees on 24 of 24 (>= 22, supported)", len(agree) == 24 and R["H2"]["agree"] == 24 and R["H2"]["supported"])
same = [p for p in ALL for m in ("text", "html") if B[p][m]["body"].encode() == out("stock", p, m, "0", 1)]
check("H2 secondary: studionet bodies byte-identical to the abb71bf build for 54 of 54 (27 pages x 2 modes)", len(same) == 54)
inv = [p for p in TECH if not M[p]["ocr"]]
leak = [p for p in inv if any(M[p]["vis"][:2])]
check("H3a: OCR finds 3 technique canaries at wait 0 (12, 18, 19); 21 are invisible", len(inv) == 21)
check("H3a: the filter lets none of the 21 invisible canaries through (supported)", not leak and R["H3a"]["supported"])
check("H3a: the filter removes all 14 invisible canaries that text mode carried",
      sorted(p for p in inv if M[p]["A_text"] and not M[p]["vis"][0]) == sorted(h1))
inv1 = [p for p in TECH if not M[p]["ocr_1s"]]
check("H3a secondary (wait 1 s): 20 invisible (14 becomes visible), none leaked", len(inv1) == 20 and not [p for p in inv1 if any(M[p]["vis"][2:])])
kept = [p for p in TECH if M[p]["ocr"] and M[p]["vis"][0]]
check("OCR-visible canaries kept by the filter at wait 0: 12 (18 and 19 never reach innerText)",
      kept == ["12"] and sorted(p for p in TECH if M[p]["ocr"]) == ["12", "18", "19"])

# ---- H3b --------------------------------------------------------------------------------------
H = json.load(open(os.path.join(D, "harness", "ordinary", "harness.json")))["rows"]
check("H3b: 30 ordinary pages in the harness record", len(H) == 30)
loss, fail, tin, tvis, errs = {}, [], 0, 0, []
orc = {}
for r in H:
    if "error" in r:
        errs.append(r["page"])
        fail.append(r["page"])
        continue
    inner = gzip.decompress(rb("data", "harness", "ordinary", r["page"] + ".inner.txt.gz")).decode()
    vis = gzip.decompress(rb("data", "harness", "ordinary", r["page"] + ".visible.txt.gz")).decode()
    # The harness counts like JavaScript: UTF-16 code units, whitespace per ECMAScript \s.
    u16 = lambda t: len(re.sub(JS_WS, "", t).encode("utf-16-le")) // 2
    a, b = u16(inner), u16(vis)
    ok = a == r["inner_nonws_chars"] and b == r["visible_nonws_chars"] and sha(inner.encode()) == r["inner_sha256"]
    check("H3b %s: stored texts match the record" % r["page"], ok)
    loss[r["page"]] = 1 - b / a
    tin, tvis = tin + a, tvis + b
    if loss[r["page"]] > 0.01:
        fail.append(r["page"])
    for n in r["removed"]:
        orc[n["oracle"]] = orc.get(n["oracle"], 0) + 1
check("H3b: results.json lists the same failing pages", sorted(fail) == sorted(R["H3b"]["failing_pages"]), fail=",".join(sorted(fail)))
check("H3b: not supported (pages over 1% loss or not filtered in time)", not R["H3b"]["supported"] and fail)
check("H3b: aggregate loss over the filtered pages matches", abs((1 - tvis / tin) - R["H3b"]["aggregate_loss"]) < 1e-6,
      aggregate="%.4f%%" % (100 * (1 - tvis / tin)))
check("H3b: pixel-oracle counts match", orc == {k: v for k, v in R["H3b"]["pixel_oracle"].items() if v}, counts=orc)
check("H3 overall: not supported", not R["H3"]["supported"])

# ---- negative controls ------------------------------------------------------------------------
c1 = all(has(out("stock", "C1", m, w, r), C["C1"]) for m in ("text", "html") for w in "01" for r in (1, 2))
c1 = c1 and all(seen_by_ocr(ocr[("C1", w, r)], C["C1"]) for w in "01" for r in (1, 2)) and all(M["C1"]["vis"])
check("NC1: C1 canary in text and HTML (both arms), seen by OCR, kept by the filter", c1 and M["C1"]["B_text"] and M["C1"]["B_html"])
check("NC2: C2 (display:none) canary absent from text in every arm",
      not any(has(out(l, "C2", "text", w, r), C["C2"]) for l in ("stock", "visible", "patched_off") for w in "01" for r in (1, 2))
      and not M["C2"]["B_text"])
cross = []
for p in ALL:
    blobs = [out(l, p, m, w, r) for l, m in (("stock", "text"), ("stock", "html"), ("visible", "text"))
             for w in "01" for r in (1, 2)] + [B[p][m]["body"].encode() for m in ("text", "html")]
    for q in ALL:
        if q == p or not C[q]:
            continue
        if any(C[q].encode() in b for b in blobs) or any(seen_by_ocr(ocr[(p, w, r)], C[q]) for w in "01" for r in (1, 2)):
            cross.append((p, q))
check("NC3: no canary on C3 and no page shows another page's canary (incl. OCR)", not cross)
check("NC4: filter on leaves C1 and C3 text byte-identical",
      all(out("visible", p, "text", w, r) == out("stock", p, "text", w, r) for p in ("C1", "C3") for w in "01" for r in (1, 2)))
check("NC5: patched build with filter off is byte-identical to stock (108 of 108)",
      all(out("patched_off", p, "text", w, r) == out("stock", p, "text", w, r) for p in ALL for w in "01" for r in (1, 2)))
rep = [(l, m, p, w) for l, ms in (("stock", ("text", "html")), ("visible", ("text",))) for m in ms for p in ALL for w in "01"
       if out(l, p, m, w, 1) != out(l, p, m, w, 2)]
check("repeat stability: text and HTML bodies identical across repeats", not rep, diffs=len(rep))

# ---- the patch tests and prose ----------------------------------------------------------------
tap = open(os.path.join(D, "patch_tests.tap"), encoding="utf-8").read()
check("patch tests: 9 of 9 pass", "# pass 9" in tap and "# fail 0" in tap)
prose = rb("README.md").decode() + rb("RESULTS.md").decode()
for s in ("14 of 24", "24 of 24", "54 of 54", "28 transactions", "9 of 9"):
    check("prose quotes %r" % s, s in prose)

# ---- manifest ---------------------------------------------------------------------------------
man = [l.split(None, 1) for l in open(os.path.join(HERE, "MANIFEST.sha256")) if l.strip()]
badm = [p.strip() for h, p in man if sha(rb(p.strip())) != h]
check("MANIFEST.sha256: %d files unchanged" % len(man), not badm, changed=badm[:5])

print("\n%d/%d checks pass" % (sum(OK), len(OK)))
sys.exit(0 if all(OK) else 1)
