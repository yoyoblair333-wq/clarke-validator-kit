#!/usr/bin/env python3
"""Independent re-derivation of every headline number. Imports nothing from cdfuzz/.

It has its own CT reader and its own calldata codec written from the GenVM spec text
(doc/website/src/spec/04-contract-interface/01-calldata.rst), with the spec-silent points decided
the way the prereg says (non-minimal ULEB128, trailing bytes, duplicate or unsorted keys, invalid
UTF-8: all rejected; key order = UTF-8 byte order; no depth limit).

  V1  the 100,000 values: count and strata
  V2  for every value the reference encoded, sha256(own encoding) == the reference digest
  V3  every value the reference refused is one this codec also refuses (lone surrogate) or a
      recursion-limit case (own iterative encoder succeeds; depth >= 500)
  V4  divergent-value count and per-cause counts recounted from the outcome codes
  V5  C2: own strict decoder's accept/reject vs the reference decoder on every input
  V6  C2: per-decoder "accepts what the reference rejects" and timeout counts recounted
  V7  power checks P1-P3 and controls K1/K2 recounted
  V8  live: budget (<= 20 tx, <= 25 requests in any minute), and every probe's calldata classified
      by this codec agrees with the probe's stated malformation
  V9  prereg hash

    python3 verify.py      writes data/verify.json, exits 1 on any failed check
"""
import collections
import gzip
import hashlib
import json
import os
import sys

sys.set_int_max_str_digits(0)
ROOT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(ROOT, "data")
S = json.load(open(os.path.join(D, "summary.json")))
ENC, DEC = S["encoders"], S["decoders"]
checks = []


def check(name, ok, detail=""):
    if isinstance(detail, dict):
        detail = json.dumps(detail, sort_keys=True)
    checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:300]})


def rows(p):
    op = gzip.open if p.endswith(".gz") else open
    with op(p, "rt") as f:
        return [json.loads(x) for x in f]


# ------------------------------------------------------------------ own CT reader (iterative)

class A:
    def __init__(self, raw):
        self.raw = raw


def ct_read(s):
    i = 0
    out = []
    todo = [["L", 1, out, None]]
    while todo:
        fr = todo[-1]
        if fr[1] == 0:
            todo.pop()
            if todo:
                par = todo[-1]
                val = fr[2] if fr[0] == "L" else {k: v for k, v in fr[2]}
                (par[2].append((par[3], val)) if par[0] == "M" else par[2].append(val))
            continue
        fr[1] -= 1
        if fr[0] == "M":
            j = s.index(";", i)
            fr[3] = bytes.fromhex(s[i:j]).decode("utf-8", "surrogatepass")
            i = j + 1
        t = s[i]
        i += 1
        if t in "lm":
            j = s.index(":", i)
            todo.append(["L" if t == "l" else "M", int(s[i:j]), [], None])
            i = j + 1
            continue
        if t in "iys":
            j = s.index(";", i)
            body = s[i:j]
            i = j + 1
            v = int(body) if t == "i" else bytes.fromhex(body) if t == "y" else \
                bytes.fromhex(body).decode("utf-8", "surrogatepass")
        elif t == "a":
            v = A(bytes.fromhex(s[i:i + 40]))
            i += 40
        else:
            v = {"n": None, "t": True, "f": False}[t]
        (fr[2].append((fr[3], v)) if fr[0] == "M" else fr[2].append(v))
    return out[0]


# ------------------------------------------------------------------ own codec from the spec text

def uleb(n, b):
    while True:
        x = n & 127
        n >>= 7
        if n:
            b.append(x | 128)
        else:
            b.append(x)
            return


def spec_encode(v):
    """Iterative. Raises UnicodeEncodeError on a lone surrogate (not UTF-8)."""
    b = bytearray()
    st = [v]
    while st:
        x = st.pop()
        if isinstance(x, tuple):          # ("key", k)
            kb = x[1].encode("utf-8")
            uleb(len(kb), b)
            b += kb
        elif x is None:
            b.append(0)
        elif x is False:
            b.append(1 << 3)
        elif x is True:
            b.append(2 << 3)
        elif isinstance(x, A):
            b.append(3 << 3)
            b += x.raw
        elif isinstance(x, int):
            uleb(x << 3 | 1 if x >= 0 else (-x - 1) << 3 | 2, b)
        elif isinstance(x, bytes):
            uleb(len(x) << 3 | 3, b)
            b += x
        elif isinstance(x, str):
            e = x.encode("utf-8")
            uleb(len(e) << 3 | 4, b)
            b += e
        elif isinstance(x, list):
            uleb(len(x) << 3 | 5, b)
            st.extend(reversed(x))
        elif isinstance(x, dict):
            ks = sorted(x, key=lambda k: k.encode("utf-8"))
            uleb(len(ks) << 3 | 6, b)
            for k in reversed(ks):
                st.append(x[k])
                st.append(("key", k))
    return bytes(b)


def spec_accepts(b):
    """Strict decision only (True/False), iterative, no depth limit."""
    p = 0
    n = len(b)

    def rd():
        nonlocal p
        r = s = 0
        while True:
            if p >= n:
                raise ValueError
            c = b[p]
            p += 1
            r |= (c & 127) << s
            if c < 128:
                if c == 0 and s:
                    raise ValueError
                return r
            s += 7

    def take(k):
        nonlocal p
        if n - p < k:
            raise ValueError
        p += k
        return b[p - k:p]

    try:
        pend = [[1, None, False]]   # remaining, last key bytes, is_map
        while pend:
            top = pend[-1]
            if top[0] == 0:
                pend.pop()
                continue
            top[0] -= 1
            if top[2]:
                kb = take(rd())
                kb.decode("utf-8")
                if top[1] is not None and kb <= top[1]:
                    raise ValueError
                top[1] = kb
            c = rd()
            t, m = c & 7, c >> 3
            if t == 0:
                if m > 3:
                    raise ValueError
                if m == 3:
                    take(20)
            elif t == 3:
                take(m)
            elif t == 4:
                take(m).decode("utf-8")
            elif t in (5, 6):
                if m > n - p:
                    raise ValueError
                pend.append([m, None, t == 6])
            elif t == 7:
                raise ValueError
        return p == n
    except (ValueError, UnicodeDecodeError):
        return False


def depth_of(v):
    best, st = 0, [(v, 0)]
    while st:
        x, d = st.pop()
        if isinstance(x, list):
            best = max(best, d + 1)
            st.extend((y, d + 1) for y in x)
        elif isinstance(x, dict):
            best = max(best, d + 1)
            st.extend((y, d + 1) for y in x.values())
    return best


# ------------------------------------------------------------------------------------- checks

check("V9 prereg sha256", hashlib.sha256(open(os.path.join(D, "prereg.json"), "rb").read()).hexdigest()
      == S["prereg_sha256"])

vals = rows(os.path.join(D, "c1", "values.jsonl.gz"))
mat = {r["id"]: r for r in rows(os.path.join(D, "c1", "matrix.jsonl.gz"))}
check("V1 C1 n == 100000", len(vals) == 100000 == S["C1"]["n_values"], len(vals))
check("V1 strata", dict(collections.Counter(v["stratum"] for v in vals)) == S["C1"]["strata"])

mism, refused_ok, refused_kind = 0, 0, collections.Counter()
for v in vals:
    r = mat[v["id"]]
    val = ct_read(v["ct"])
    try:
        mine = spec_encode(val)
    except UnicodeEncodeError:
        mine = None
    if r["ref_ok"] == 1:
        if mine is None or hashlib.sha256(mine.hex().encode()).hexdigest()[:16] != r["ref"]:
            mism += 1
    else:
        if mine is None:
            refused_kind["lone_surrogate"] += 1
            refused_ok += 1
        elif depth_of(val) >= 500:
            refused_kind["recursion_depth>=500"] += 1
            refused_ok += 1
check("V2 own spec encoding == reference bytes for every value the reference encodes",
      mism == 0, "mismatches=%d of %d" % (mism, S["C1"]["reference_encodes"]))
check("V3 every reference refusal explained (lone surrogate or depth>=500)",
      refused_ok == S["C1"]["reference_refuses"], dict(refused_kind))

div = [r for r in mat.values() if len(set(r["e"]) - {"U"}) > 1 or len(set(r["dd"])) > 1]
check("V4 divergent values recount", len(div) == S["C1"]["divergent_values"], len(div))
cause = collections.Counter()
for r in div:
    if r["e"] == "====XUU":
        cause["RC1_js_encodes_lone_surrogate"] += 1
    elif r["dd"] == "======RR" and len(set(r["e"])) == 1:
        cause["RC2_rust_rc7_depth_limit_128_on_decode"] += 1
    elif r["ref_ok"] == 0 and r["s"] == "deep":
        cause["RC3_python_recursion_limit_on_encode"] += 1
    else:
        cause["other"] += 1
check("V4 causes recount", dict(cause) == {k: v for k, v in S["C1"]["divergent_by_cause"].items()}, dict(cause))
rc2_depth_ok = all(r["d"] > 128 for r in div if r["dd"] == "======RR")
check("V4 every RC2 value is deeper than 128", rc2_depth_ok)
p = collections.Counter()
for r in mat.values():
    if r["ref_ok"] == 1:
        p["utf16"] += r["eb"][0] == "X"
        p["negoff"] += r["eb"][1] == "X"
check("V7 P1 broken-utf16sort flagged >= 1", p["utf16"] >= 1 and p["utf16"] == S["C1"]["power"]["broken-utf16sort"]["flagged"],
      p["utf16"])
check("V7 P2 broken-negoff flagged >= 1", p["negoff"] >= 1 and p["negoff"] == S["C1"]["power"]["broken-negoff"]["flagged"],
      p["negoff"])

# C2
inp = {x["id"]: x for x in rows(os.path.join(D, "c2", "inputs.jsonl.gz"))}
m2 = rows(os.path.join(D, "c2", "matrix.jsonl.gz"))
W = json.load(open(os.path.join(D, "withheld.json")))
P = json.load(open(os.path.join(D, "prereg.json")))
check("V5 C2 n (public subset)", len(m2) == S["C2"]["n_inputs"] and len(inp) == len(m2), len(m2))
check("V5 C2 public + withheld == pre-registered size",
      len(m2) + W["c2_inputs"] == S["C2"]["n_inputs_total"]
      and sum(1 for r in m2 if r["f"] == "M_mutant") + W["c2_mutants"] == P["claims"]["C2"]["n_mutants"],
      "%d + %d" % (len(m2), W["c2_inputs"]))
agree, dis_kind = 0, collections.Counter()
for r in m2:
    mine = spec_accepts(bytes.fromhex(inp[r["id"]]["h"]))
    ref = r["ref_ok"] == 1
    if mine == ref:
        agree += 1
    else:
        dis_kind["own_accepts_ref_rejects" if mine else "own_rejects_ref_accepts"] += 1
deep_rec = sum(1 for r in m2 if r["ref_ok"] != 1 and r["f"].startswith("F13") and spec_accepts(bytes.fromhex(inp[r["id"]]["h"])))
check("V5 own strict decoder == reference decision, except Python-recursion depth cases",
      agree + deep_rec == len(m2) and dis_kind.get("own_rejects_ref_accepts", 0) == 0,
      "agree=%d deep_recursion=%d other=%s" % (agree, deep_rec, dict(dis_kind)))
acc = collections.Counter()
tmo = collections.Counter()
dis = 0
for r in m2:
    a = {DEC[i] for i, c in enumerate(r["c"]) if c in "=XA"}
    if r["ref_ok"] != 1:
        for d_ in a:
            acc[d_] += 1
    for i, c in enumerate(r["c"]):
        if c in "TW":
            tmo[DEC[i]] += 1
    if 0 < len(a) < len(DEC) or "X" in r["c"] or "T" in r["c"]:
        dis += 1
check("V6 C2 disagreement count", dis == S["C2"]["inputs_with_disagreement"], dis)
check("V6 accepts-what-reference-rejects per decoder",
      {d_: acc[d_] for d_ in DEC} == S["C2"]["accepts_input_reference_rejects"], dict(acc))
check("V6 public C2 subset holds no withheld input", sum(tmo.values()) == 0
      and S["C2"]["withheld_inputs_by_decoder"] == W["c2_by_decoder"], dict(tmo))
pc2 = os.path.join(ROOT, "private", "c2_withheld.jsonl")
if os.path.exists(pc2):          # optional: only on the machine that holds the private data
    pv = rows(pc2)
    check("V6p private withheld rows: count matches and own strict decoder rejects every one",
          len(pv) == W["c2_inputs"] and not any(spec_accepts(bytes.fromhex(x["h"])) for x in pv), len(pv))
p3 = sum(1 for r in m2 if r["ref_ok"] != 1 and r["cb"][0] == "A")
check("V7 P3 broken-overlong flagged >= 1", p3 >= 1 and p3 == S["C2"]["power_P3_broken_overlong_flagged"], p3)

k1 = rows(os.path.join(D, "controls", "k1_corpus_decode.jsonl"))
for corpus, k in S["controls"]["K1"].items():
    xs = [x for x in k1 if x["corpus"] == corpus]
    acc1 = [x for x in xs if x["ref_ok"] == 1]
    check("V7 K1 %s: accepted inputs identical across all decoders" % corpus,
          len(acc1) == k["reference_accepts"] and sum(set(x["c"]) == {"="} for x in acc1) == k["accepted_all_identical"],
          "%d/%d" % (k["accepted_all_identical"], len(acc1)))
k2 = rows(os.path.join(D, "controls", "k2_corpus_encode.jsonl"))
check("V7 K2 encoders identical on materialised corpus",
      sum(set(x["c"]) == {"="} for x in k2) == S["controls"]["K2"]["all_encoders_identical"],
      "%d/%d" % (S["controls"]["K2"]["all_encoders_identical"], len(k2)))

# live
lp = os.path.join(D, "live", "run.json")
if os.path.exists(lp):
    L = json.load(open(lp))
    check("V8 live transactions <= 20", L["sent"] <= 20, L["sent"])
    rq = L.get("requests") or {}
    check("V8 live requests <= 25 in any 60 s", (rq.get("max_in_60s") or 0) <= 25, rq)
    expect_valid = {"R00_control_s": True, "R00_control_m": True, "R01_js_lone_surrogate": True,
                    "R02_js_surrogate_keys_unsorted": False, "R03_js_surrogate_keys_duplicate": False,
                    "R04_overlong_header": False, "R05_dup_key": False, "R06_unsorted_key": False,
                    "R07_bad_utf8": False, "R08_trailing": False, "R09_depth_128": True,
                    "R11_depth_1100": True, "R12_memoryview_result": True, "W01_js_lone_surrogate_put": True,
                    "W02_overlong_put": False, "W03_js_duplicate_key_put": False}
    plw = os.path.join(ROOT, "private", "live_withheld.json")
    if os.path.exists(plw):      # optional: private data present
        pw = json.load(open(plw))
        check("V8p withheld probes absent from public run.json", len(pw) == W["live_probes"]
              and not set(pw) & set(L["probes"]), "%d withheld" % len(pw))
    bad = [k for k, pr in L["probes"].items() if spec_accepts(bytes.fromhex(pr["calldata_hex"])) != expect_valid.get(k)]
    check("V8 each probe's calldata is valid/invalid exactly as labelled", not bad, bad)
    mvp = L["probes"].get("R12_memoryview_result") or {}
    if mvp.get("result_hex"):
        check("V8 memoryview result is not valid calldata on its own terms",
              not spec_accepts(bytes.fromhex(mvp["result_hex"])) or mvp["result_hex"] != spec_encode([b"\x01\x02", "after"]).hex(),
              mvp["result_hex"][:80])
else:
    check("V8 live run present", False, "data/live/run.json missing")

ok = all(c["ok"] for c in checks)
json.dump({"pass": ok, "checks": checks}, open(os.path.join(D, "verify.json"), "w"), indent=1)
for c in checks:
    print("%s  %s  %s" % ("PASS" if c["ok"] else "FAIL", c["check"], c["detail"]))
print("verify:", "PASS" if ok else "FAIL", "(%d checks)" % len(checks))
sys.exit(0 if ok else 1)
