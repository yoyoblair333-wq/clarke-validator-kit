"""Orchestrator: build inputs, run every adapter over them, write raw outputs and compact matrices.

    python -m cdfuzz.run all          # gen -> c1 -> c2 -> controls -> flavors (offline, ~10 min)
    python -m cdfuzz.run c1|c2|controls|flavors

Raw adapter outputs (full bytes / decoded values) go to work/raw/*.jsonl.gz (large, gitignored,
hashed into MANIFEST.json). The records of the run are the compact files in data/:
  data/c1/values.jsonl.gz        the 100,000 generated values (CT)
  data/c1/matrix.jsonl.gz        per value: reference digest + one outcome code per implementation
  data/c1/divergent.jsonl.gz     every divergent value with every implementation's full output
  data/c2/inputs.jsonl.gz        malformed inputs (families + mutants)
  data/c2/matrix.jsonl.gz        per input: one outcome code per decoder
  data/controls/*.jsonl          K1/K2 corpus runs, P1-P3 power checks
Outcome codes: '=' same bytes/value as the reference, 'X' different output, 'R' rejected,
'U' unrepresentable in that language, 'T' timeout (>1 s JS / >5 s Python), '-' not applicable.
"""
import glob
import gzip
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from cdfuzz import gen, malformed  # noqa: E402
from cdfuzz.pins import ENCODERS, DECODERS, REFERENCE  # noqa: E402

WORK = os.path.join(ROOT, "work")
RAW = os.path.join(WORK, "raw")
DATA = os.path.join(ROOT, "data")
SRC = os.path.join(WORK, "src")
PY = os.path.join(WORK, "venv", "bin", "python")
SEED_C1, SEED_C2 = 20261204, 20261205
N_C1 = int(os.environ.get("CDFUZZ_N", 100_000))
N_MUT = int(os.environ.get("CDFUZZ_NMUT", 50_000))
BROKEN_ENC = ["broken-utf16sort", "broken-negoff"]
BROKEN_DEC = ["broken-overlong"]


def cmd(impl, flavor=None):
    fl = ["--flavor", flavor] if flavor else []
    if impl.startswith(("genlayer-py", "genvm-py-std", "studio-backend", "broken-")):
        return [PY, "-I", os.path.join(ROOT, "cdfuzz", "pyworker.py"), impl, SRC] + fl, None
    if impl.startswith("genlayer-js"):
        shutil.copyfile(os.path.join(ROOT, "cdfuzz", "jsworker.mjs"), os.path.join(WORK, "node", "jsworker.mjs"))
        return ["node", "--max-old-space-size=4096", "jsworker.mjs"] + fl, os.path.join(WORK, "node")
    mode = {"genvm-rs@v0.3.0-rc7": "rc7", "genvm-rs@v0.2.16": "v0216", "genvm-rs-codec@v0.3.0-rc7": "rc7-codec"}[impl]
    return [os.path.join(WORK, "rs-target", "release", "cdfuzz-rs"), mode], None


def run_worker(impl, reqs, tag, flavor=None):
    """Run one adapter over a list of request dicts; return {id: reply}. Raw replies saved gz."""
    os.makedirs(RAW, exist_ok=True)
    safe = impl.replace("@", "_").replace("/", "_")
    rin = os.path.join(RAW, "%s__%s%s.req.jsonl" % (tag, safe, "__" + flavor if flavor else ""))
    rout = rin.replace(".req.jsonl", ".out.jsonl")
    with open(rin, "w") as f:
        for r in reqs:
            f.write(json.dumps(r) + "\n")
    c, cwd = cmd(impl, flavor)
    with open(rin) as fi, open(rout, "w") as fo:
        p = subprocess.run(c, stdin=fi, stdout=fo, stderr=subprocess.PIPE, cwd=cwd)
    if p.returncode != 0:
        raise RuntimeError("%s exited %d: %s" % (impl, p.returncode, p.stderr.decode()[-500:]))
    res = {}
    with open(rout) as f:
        for line in f:
            r = json.loads(line)
            res[r["id"]] = r
    if len(res) != len(reqs):
        raise RuntimeError("%s answered %d of %d" % (impl, len(res), len(reqs)))
    with open(rout, "rb") as f, gzip.open(rout + ".gz", "wb") as g:
        shutil.copyfileobj(f, g)
    os.remove(rout)
    os.remove(rin)
    return res


def run_many(jobs):
    """jobs: list of (impl, reqs, tag, flavor). Run in parallel, return {(impl, flavor): replies}."""
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {(j[0], j[3]): ex.submit(run_worker, *j) for j in jobs}
        return {k: f.result() for k, f in futs.items()}


def sha12(s):
    return hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()[:16]


def wjsonl(path, rows, gz=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    op = gzip.open if gz else open
    kw = {"mtime": 0} if gz else {}
    if gz:
        with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
            for r in rows:
                f.write((json.dumps(r, sort_keys=True) + "\n").encode())
        return
    with op(path, "w", **kw) as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def rjsonl(path):
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt") as f:
        return [json.loads(x) for x in f]


def code_of(rep, ref_key, ref_val):
    ok = rep["ok"]
    if ok == 1:
        v = rep.get(ref_key)
        return "=" if v == ref_val else "X"
    return {0: "R", -1: "U", 2: "T", -2: "-"}[ok]


# ------------------------------------------------------------------------------------------- C1

def c1():
    rows = list(gen.generate(N_C1, SEED_C1))
    wjsonl(os.path.join(DATA, "c1", "values.jsonl.gz"), rows, gz=True)
    enc_reqs = [{"id": r["id"], "op": "e", "ct": r["ct"]} for r in rows]
    encs = run_many([(i, enc_reqs, "c1enc", None) for i in ENCODERS + BROKEN_ENC])
    ref = encs[(REFERENCE, None)]
    # bytes to decode: the reference encoding; plus every distinct non-reference encoder output
    dec_reqs, extra = [], []
    for r in rows:
        rr = ref[r["id"]]
        if rr["ok"] == 1:
            dec_reqs.append({"id": "%d" % r["id"], "op": "d", "h": rr["h"]})
        seen = {rr.get("h")}
        for impl in ENCODERS:
            o = encs[(impl, None)][r["id"]]
            if o["ok"] == 1 and o["h"] not in seen:
                seen.add(o["h"])
                extra.append({"id": "%d|%s" % (r["id"], impl), "op": "d", "h": o["h"]})
    decs = run_many([(i, dec_reqs + extra, "c1dec", None) for i in DECODERS])
    ref_dec = decs[(REFERENCE, None)]
    matrix, divergent = [], []
    for r in rows:
        i = r["id"]
        rr = ref[i]
        row = {"id": i, "s": r["stratum"], "d": r["depth"], "ref": sha12(rr["h"]) if rr["ok"] == 1 else None,
               "ref_ok": rr["ok"]}
        ecodes = {}
        for impl in ENCODERS + BROKEN_ENC:
            o = encs[(impl, None)][i]
            if rr["ok"] == 1:
                ecodes[impl] = code_of(o, "h", rr["h"])
            else:
                ecodes[impl] = {1: "X", 0: "R", -1: "U", 2: "T"}[o["ok"]] if o["ok"] != 0 else "="
        dcodes = {}
        if rr["ok"] == 1:
            rd = ref_dec["%d" % i]
            for impl in DECODERS:
                dcodes[impl] = code_of(decs[(impl, None)]["%d" % i], "ct", rd.get("ct"))
        row["e"] = "".join(ecodes[x] for x in ENCODERS)
        row["eb"] = "".join(ecodes[x] for x in BROKEN_ENC)
        row["dd"] = "".join(dcodes.get(x, "-") for x in DECODERS)
        matrix.append(row)
        enc_div = len({c for c in row["e"] if c != "U"}) > 1
        dec_div = len(set(row["dd"])) > 1
        if enc_div or dec_div:
            full = {"id": i, "stratum": r["stratum"], "depth": r["depth"], "ct": r["ct"] if len(r["ct"]) < 4000 else None,
                    "ct_sha": sha12(r["ct"]), "enc": {}, "dec_of_ref": {}, "dec_of_other": {}}
            for impl in ENCODERS:
                o = encs[(impl, None)][i]
                full["enc"][impl] = {k: o[k] for k in ("ok", "h", "e") if k in o}
                if "h" in o and len(o["h"]) > 8000:
                    full["enc"][impl]["h"] = "sha:" + sha12(o["h"])
            if rr["ok"] == 1:
                for impl in DECODERS:
                    o = decs[(impl, None)]["%d" % i]
                    full["dec_of_ref"][impl] = {k: (o[k] if k != "ct" or len(o[k]) < 4000 else "sha:" + sha12(o[k]))
                                                for k in ("ok", "ct", "e") if k in o}
            for impl in ENCODERS:
                key = "%d|%s" % (i, impl)
                if key in decs[(REFERENCE, None)]:
                    full["dec_of_other"][impl] = {
                        d: {k: v for k, v in decs[(d, None)][key].items() if k in ("ok", "e", "ct")} for d in DECODERS}
            divergent.append(full)
    wjsonl(os.path.join(DATA, "c1", "matrix.jsonl.gz"), matrix, gz=True)
    wjsonl(os.path.join(DATA, "c1", "divergent.jsonl.gz"), divergent, gz=True)
    print("c1: %d values, %d divergent" % (len(rows), len(divergent)))


# ------------------------------------------------------------------------------------------- C2

def c2():
    fam = malformed.families(SEED_C2)
    vals = rjsonl(os.path.join(RAW, "c1enc__" + REFERENCE.replace("@", "_") + ".out.jsonl.gz"))
    encs = sorted(v["h"] for v in vals if v["ok"] == 1 and len(v["h"]) < 400)
    muts = malformed.mutants(encs, N_MUT, SEED_C2)
    inputs = []
    for k, x in enumerate(fam + muts):
        inputs.append(dict(x, id=k))
    wjsonl(os.path.join(DATA, "c2", "inputs.jsonl.gz"), inputs, gz=True)
    reqs = [{"id": x["id"], "op": "d", "h": x["h"]} for x in inputs]
    decs = run_many([(i, reqs, "c2dec", None) for i in DECODERS + BROKEN_DEC])
    ref = decs[(REFERENCE, None)]
    matrix, dis = [], []
    for x in inputs:
        i = x["id"]
        rr = ref[i]
        codes = {}
        for impl in DECODERS + BROKEN_DEC:
            o = decs[(impl, None)][i]
            if rr["ok"] == 1:
                codes[impl] = code_of(o, "ct", rr["ct"])
            else:
                codes[impl] = {1: "A", 0: "R", 2: "T"}[o["ok"]]
        row = {"id": i, "f": x["family"], "ref_ok": rr["ok"], "c": "".join(codes[d] for d in DECODERS),
               "cb": "".join(codes[d] for d in BROKEN_DEC)}
        matrix.append(row)
        acc = {codes[d] in "=XA" for d in DECODERS}
        if len(acc) > 1 or "X" in row["c"] or "T" in row["c"]:
            dis.append({"id": i, "family": x["family"], "h": x["h"], "note": x.get("note", ""),
                        "out": {d: {k: decs[(d, None)][i][k] for k in ("ok", "ct", "e") if k in decs[(d, None)][i]}
                                for d in DECODERS}})
    wjsonl(os.path.join(DATA, "c2", "matrix.jsonl.gz"), matrix, gz=True)
    wjsonl(os.path.join(DATA, "c2", "disagreements.jsonl"), dis)
    print("c2: %d inputs (%d family, %d mutants), %d with disagreement" % (len(inputs), len(fam), len(muts), len(dis)))


# ------------------------------------------------------------------------------------- controls

def _fuzz_builder_value(buf):
    """GenVM rc7 fuzz/src/calldata_encoding.py materialisation, reproduced line for line, including
    its two quirks (the map branch is unreachable because both branches test kind == 1, and kind 5
    calls fetch_str() without returning, giving None)."""
    class Stop(Exception):
        pass

    state = {"b": buf}

    def fetch(n):
        if len(state["b"]) < n:
            raise Stop()
        r, state["b"] = state["b"][:n], state["b"][n:]
        return r

    def fetch_str():
        try:
            return fetch(fetch(1)[0]).decode("utf-8")
        except UnicodeDecodeError:
            raise Stop()

    def atom():
        kind = fetch(1)[0] % 6
        if kind == 0:
            return int.from_bytes(fetch(7), signed=True)
        if kind == 1:
            return True
        if kind == 2:
            return False
        if kind == 3:
            return None
        if kind == 4:
            return fetch(fetch(1)[0])
        if kind == 5:
            fetch_str()
        return None

    def anyv(depth):
        if depth == 0:
            return atom()
        kind = fetch(1)[0] % 3
        if kind == 0:
            return atom()
        if kind == 1:
            le = fetch(1)[0]
            return [anyv(depth - 1) for _ in range(le)]
        if kind == 1:  # noqa: unreachable, as in the original
            return {}
        return None

    try:
        depth = fetch(1)[0] % 5
        return anyv(depth), True
    except Stop:
        return None, False


def controls():
    from cdfuzz import ct
    out = {}
    # K1: GenVM decoding corpora through every decoder
    k1 = []
    for corpus, pat in (("py-std calldata_decoding",
                         "genvm-rc7/runners/genlayer-py-std/fuzz/inputs/calldata_decoding/*"),
                        ("rust genvm-common-decode", "genvm-rc7/executor/crates/calldata/fuzz/inputs-genvm-common-decode/*")):
        for p in sorted(glob.glob(os.path.join(SRC, pat))):
            k1.append({"corpus": corpus, "file": os.path.basename(p), "h": open(p, "rb").read().hex()})
    for n, x in enumerate(k1):
        x["id"] = n
    reqs = [{"id": x["id"], "op": "d", "h": x["h"]} for x in k1]
    decs = run_many([(i, reqs, "k1dec", None) for i in DECODERS])
    rows = []
    for x in k1:
        ref = decs[(REFERENCE, None)][x["id"]]
        codes = "".join(code_of(decs[(d, None)][x["id"]], "ct", ref.get("ct")) if ref["ok"] == 1 else
                        {1: "A", 0: "R", 2: "T"}[decs[(d, None)][x["id"]]["ok"]] for d in DECODERS)
        rows.append({"corpus": x["corpus"], "file": x["file"], "ref_ok": ref["ok"], "c": codes, "h": x["h"][:200]})
    wjsonl(os.path.join(DATA, "controls", "k1_corpus_decode.jsonl"), rows)
    # K2: encoding corpus materialised with GenVM's own builder, through every encoder
    k2 = []
    for p in sorted(glob.glob(os.path.join(SRC, "genvm-rc7/runners/genlayer-py-std/fuzz/inputs/calldata_encoding/*"))):
        v, ok = _fuzz_builder_value(open(p, "rb").read())
        if ok:
            k2.append({"file": os.path.basename(p), "ct": ct.dumps(v)})
    for n, x in enumerate(k2):
        x["id"] = n
    reqs = [{"id": x["id"], "op": "e", "ct": x["ct"]} for x in k2]
    encs = run_many([(i, reqs, "k2enc", None) for i in ENCODERS])
    rows2 = []
    for x in k2:
        ref = encs[(REFERENCE, None)][x["id"]]
        rows2.append({"file": x["file"], "ct": x["ct"][:200], "ref_ok": ref["ok"],
                      "c": "".join(code_of(encs[(e, None)][x["id"]], "h", ref.get("h")) for e in ENCODERS)})
    wjsonl(os.path.join(DATA, "controls", "k2_corpus_encode.jsonl"), rows2)
    print("controls: K1 %d inputs, K2 %d materialised of %d files" % (
        len(rows), len(rows2), len(glob.glob(os.path.join(SRC, "genvm-rc7/runners/genlayer-py-std/fuzz/inputs/calldata_encoding/*")))))
    return out


# -------------------------------------------------------------------------------------- flavors

def flavors():
    """E1 (exploratory): host-language types other than the canonical ones."""
    rows = rjsonl(os.path.join(DATA, "c1", "values.jsonl.gz"))
    rng = random.Random(20261206)
    with_bytes = [r for r in rows if "y" in r["ct"] and len(r["ct"]) < 3000]
    sub = rng.sample(with_bytes, min(3000, len(with_bytes)))
    reqs = [{"id": r["id"], "op": "e", "ct": r["ct"]} for r in sub]
    jobs = [(i, reqs, "e1", None) for i in ENCODERS[:5]]
    jobs += [(i, reqs, "e1", fl) for i in ENCODERS[:4] for fl in ("bytearray", "memoryview")]
    jobs += [("genlayer-js@2.2.0", reqs, "e1", fl) for fl in ("number", "object", "buffer")]
    res = run_many(jobs)
    out = []
    for (impl, fl), rep in sorted(res.items(), key=lambda k: (k[0][0], k[0][1] or "")):
        if fl is None:
            continue
        base = res[(impl, None)]
        same = sum(1 for r in sub if rep[r["id"]] == base[r["id"]])
        diff = [r["id"] for r in sub if rep[r["id"]] != base[r["id"]]]
        ex = None
        if diff:
            j = diff[0]
            ex = {"id": j, "base": base[j], "flavor": rep[j]}
        out.append({"impl": impl, "flavor": fl, "n": len(sub), "same_as_canonical": same, "differs": len(diff),
                    "example": ex})
    wjsonl(os.path.join(DATA, "e1_flavors.jsonl"), out)
    for o in out:
        print("e1 %-26s %-10s differs %d of %d" % (o["impl"], o["flavor"], o["differs"], o["n"]))


def main(argv):
    what = argv[0] if argv else "all"
    if what in ("c1", "all"):
        c1()
    if what in ("c2", "all"):
        c2()
    if what in ("controls", "all"):
        controls()
    if what in ("flavors", "all"):
        flavors()
    if what in ("c2", "controls", "all"):
        from cdfuzz import redact
        redact.main()


if __name__ == "__main__":
    main(sys.argv[1:])
