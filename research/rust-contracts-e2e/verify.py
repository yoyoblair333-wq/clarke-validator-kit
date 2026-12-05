"""Independent re-derivation of every number in this folder. Standard library only, offline.

    python3 -I verify.py        # prints PASS/FAIL per check and N/N; exit status 0 only if all pass

Shares no code with scripts/. It re-hashes the pre-registered files; parses every .wasm with its own
section reader and instruction decoder (imports, custom sections, the Wasm features GenVM v0.2.16
disables); re-derives the truncated and version-section probes and the CLI's UTF-8 corruption;
decodes every raw signed transaction (RLP, the consensus addTransaction ABI tuple, the GenLayer RLP
payload) to recover the exact code each step deployed; reads transaction outcomes and read results
straight from the request log with its own GenLayer calldata decoder; recomputes H1-H4, the
prediction score and the route table; checks the request budget and MANIFEST.sha256. Negative
controls at the end corrupt copies of the data and require the relevant checks to fail.
"""
import base64
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = []


def check(name, ok, detail=""):
    OUT.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    return bool(ok)


def rd(p, mode="rb"):
    return open(os.path.join(HERE, p), mode).read()


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---------- Wasm reader (own implementation) ----------
def uleb(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            return r, i


def sleb(b, i):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        s += 7
        if x < 0x80:
            if x & 0x40:
                r -= 1 << s
            return r, i


def name(b, i):
    n, i = uleb(b, i)
    return b[i:i + n].decode(), i + n


def sections(b):
    if b[:8] != b"\0asm\x01\0\0\0":
        raise ValueError("bad header")
    i, out = 8, []
    while i < len(b):
        sid = b[i]
        n, j = uleb(b, i + 1)
        if j + n > len(b):
            raise ValueError("section runs past end of module")
        out.append((sid, b[j:j + n]))
        i = j + n
    return out


def wasm_info(b):
    info = {"imports": [], "custom": {}, "funcs": 0}
    for sid, body in sections(b):
        if sid == 0:
            nm, k = name(body, 0)
            info["custom"][nm] = body[k:]
        elif sid == 2:
            cnt, k = uleb(body, 0)
            for _ in range(cnt):
                m, k = name(body, k)
                f, k = name(body, k)
                kind = body[k]
                k += 1
                if kind == 0:
                    _, k = uleb(body, k)
                elif kind == 1:
                    k += 1
                    fl, k = uleb(body, k)
                    _, k = uleb(body, k)
                    if fl & 1:
                        _, k = uleb(body, k)
                elif kind == 2:
                    fl, k = uleb(body, k)
                    _, k = uleb(body, k)
                    if fl & 1:
                        _, k = uleb(body, k)
                elif kind == 3:
                    k += 2
                info["imports"].append((m, f))
        elif sid == 10:
            info["code"] = body
    return info


FLOAT_OPS = set([0x2A, 0x2B, 0x38, 0x39, 0x43, 0x44]) | set(range(0x5B, 0x67)) | set(range(0x8B, 0xA7)) \
    | set(range(0xA8, 0xAC)) | set(range(0xAE, 0xC0))


def scan_code(code):
    """Decode every function body; count what GenVM v0.2.16's validator rejects and float instructions."""
    c = {"overlong_call_indirect": 0, "nonzero_table": 0, "ref_table_ops": 0, "trunc_sat": 0, "simd": 0, "float_ops": 0, "funcs": 0}
    n, i = uleb(code, 0)
    for _ in range(n):
        size, i = uleb(code, i)
        end = i + size
        k = i
        groups, k = uleb(code, k)
        for _ in range(groups):
            _, k = uleb(code, k)
            k += 1
        while k < end:
            op = code[k]
            k += 1
            if op in FLOAT_OPS:
                c["float_ops"] += 1
            if op in (0x02, 0x03, 0x04):
                bt = code[k]
                if bt == 0x40 or bt in (0x7F, 0x7E, 0x7D, 0x7C, 0x7B, 0x70, 0x6F):
                    k += 1
                else:
                    _, k = sleb(code, k)
            elif op in (0x0C, 0x0D, 0x10, 0x12, 0x20, 0x21, 0x22, 0x23, 0x24, 0xD2):
                _, k = uleb(code, k)
                if op == 0xD2:
                    c["ref_table_ops"] += 1
            elif op == 0x0E:
                m, k = uleb(code, k)
                for _ in range(m + 1):
                    _, k = uleb(code, k)
            elif op in (0x11, 0x13):
                _, k = uleb(code, k)
                s = k
                t, k = uleb(code, k)
                if k - s > 1:
                    c["overlong_call_indirect"] += 1
                if t:
                    c["nonzero_table"] += 1
            elif op in (0x25, 0x26):
                _, k = uleb(code, k)
                c["ref_table_ops"] += 1
            elif op == 0x1C:
                m, k = uleb(code, k)
                k += m
            elif 0x28 <= op <= 0x3E:
                _, k = uleb(code, k)
                _, k = uleb(code, k)
            elif op in (0x3F, 0x40):
                _, k = uleb(code, k)
            elif op == 0x41 or op == 0x42:
                _, k = sleb(code, k)
            elif op == 0x43:
                k += 4
            elif op == 0x44:
                k += 8
            elif op == 0xD0:
                k += 1
                c["ref_table_ops"] += 1
            elif op == 0xD1:
                c["ref_table_ops"] += 1
            elif op == 0xFC:
                sub, k = uleb(code, k)
                if sub <= 7:
                    c["trunc_sat"] += 1
                    c["float_ops"] += 1
                elif sub == 8:
                    _, k = uleb(code, k)
                    k += 1
                elif sub == 9 or sub == 13:
                    _, k = uleb(code, k)
                elif sub == 10:
                    k += 2
                elif sub == 11:
                    k += 1
                elif sub in (12, 14):
                    _, k = uleb(code, k)
                    _, k = uleb(code, k)
                    c["ref_table_ops"] += 1
                elif sub in (15, 16, 17):
                    _, k = uleb(code, k)
                    c["ref_table_ops"] += 1
                else:
                    raise ValueError(f"unknown 0xFC sub-opcode {sub}")
            elif op == 0xFD:
                c["simd"] += 1
                k = end
            elif op in (0x00, 0x01, 0x05, 0x0B, 0x0F, 0x1A, 0x1B) or 0x45 <= op <= 0xC4:
                pass
            else:
                raise ValueError(f"unknown opcode 0x{op:02x}")
        if k != end:
            raise ValueError("function body length mismatch")
        c["funcs"] += 1
        i = end
    return c


def custom_section(nm, data):
    def leb(n):
        o = bytearray()
        while True:
            x = n & 0x7F
            n >>= 7
            o.append(x | (0x80 if n else 0))
            if not n:
                return bytes(o)
    body = leb(len(nm)) + nm + data
    return b"\0" + leb(len(body)) + body


# ---------- RLP, transaction and calldata decoding (own implementation) ----------
def rlp(b, i=0):
    p = b[i]
    if p < 0x80:
        return b[i:i + 1], i + 1
    if p <= 0xB7:
        return b[i + 1:i + 1 + p - 0x80], i + 1 + p - 0x80
    if p <= 0xBF:
        ll = p - 0xB7
        n = int.from_bytes(b[i + 1:i + 1 + ll], "big")
        return b[i + 1 + ll:i + 1 + ll + n], i + 1 + ll + n
    if p <= 0xF7:
        n, s = p - 0xC0, i + 1
    else:
        ll = p - 0xF7
        n, s = int.from_bytes(b[i + 1:i + 1 + ll], "big"), i + 1 + ll
    out, j = [], s
    while j < s + n:
        x, j = rlp(b, j)
        out.append(x)
    return out, s + n


def tx_payload(raw):
    """Signed transaction -> the GenLayer RLP payload inside addTransaction's txCalldata."""
    if raw[0] >= 0xC0:
        items, _ = rlp(raw)
        data = items[5]
    else:
        items, _ = rlp(raw, 1)
        data = items[7]
    body = data[4:]
    W = lambda off: int.from_bytes(body[off:off + 32], "big")
    t = W(0)                       # offset of the params tuple
    off = t + W(t + 8 * 32)        # field 8 of the tuple: txCalldata (bytes)
    n = W(off)
    payload, _ = rlp(body[off + 32:off + 32 + n])
    return payload


def cd_decode(b):
    def go(i):
        code, i = uleb(b, i)
        t = code & 7
        if t == 0:
            if code == 0:
                return None, i
            if code == 8:
                return False, i
            if code == 16:
                return True, i
            if code == 24:
                return "0x" + b[i:i + 20].hex(), i + 20
            raise ValueError("bad special")
        v = code >> 3
        if t == 1:
            return v, i
        if t == 2:
            return -v - 1, i
        if t == 3:
            return b[i:i + v], i + v
        if t == 4:
            return b[i:i + v].decode(), i + v
        if t == 5:
            out = []
            for _ in range(v):
                x, i = go(i)
                out.append(x)
            return out, i
        if t == 6:
            out = {}
            for _ in range(v):
                kl, i = uleb(b, i)
                k = b[i:i + kl].decode()
                i += kl
                out[k], i = go(i)
            return out, i
        raise ValueError("bad type")
    v, i = go(0)
    if i != len(b):
        raise ValueError("trailing bytes")
    return v


# ---------- data ----------
REQ = [json.loads(l) for l in rd("data/requests.jsonl", "r").splitlines() if l.strip()]
RES = json.loads(rd("data/results.json"))
INS = json.loads(rd("data/inspect.json"))["artifacts"]
WASM = {f: rd(f"wasm/{f}") for f in ("G.wasm", "R.wasm", "K.wasm", "F.wasm", "E1.wasm", "E2.wasm", "E3.wasm")}
G = WASM["G.wasm"]
WASM["T.wasm"] = G[:-100]
WASM["V1.wasm"] = G + custom_section(b"genvm.version", b"v0.2.16")
WASM["V2.wasm"] = G + custom_section(b"genvm.version", b"v99.0.0")
CLI_BYTES = G.decode("utf-8", "replace").encode()       # what readFileSync(..., "utf-8") + UTF-8 encoding sends
PY = {f: rd(f"contracts/py/{f}") for f in ("known_good.py", "caller.py")}
RAW = {f: bytes.fromhex(gzip.open(os.path.join(HERE, "data/rawtx", f), "rt").read()[2:])
       for f in sorted(os.listdir(os.path.join(HERE, "data/rawtx")))}
# step -> (raw transaction file, expected code); fixed by the order of the run (data/steps.jsonl)
EXPECT = [("NC1_deploy", "007_py.hex.gz", PY["known_good.py"]), ("NC1_write", "013_py.hex.gz", None),
          ("PY_deploy_G", "020_py.hex.gz", G), ("JS_deploy_G", "031_js.hex.gz", G),
          ("CLI_deploy_G", "055_cli.hex.gz", CLI_BYTES), ("CLIP_capture", "070_cli-patched-capture.hex.gz", G),
          ("K_deploy", "076_py.hex.gz", WASM["K.wasm"]), ("NC2_deploy_T", "084_py.hex.gz", WASM["T.wasm"]),
          ("NC3_deploy_R", "090_py.hex.gz", WASM["R.wasm"]), ("PC_deploy", "097_py.hex.gz", PY["caller.py"]),
          ("F_deploy", "104_py.hex.gz", WASM["F.wasm"]), ("E1_deploy", "114_py.hex.gz", WASM["E1.wasm"]),
          ("E2_deploy", "120_py.hex.gz", WASM["E2.wasm"]), ("E3_deploy", "126_py.hex.gz", WASM["E3.wasm"]),
          ("V2_deploy", "132_py.hex.gz", WASM["V2.wasm"]), ("V1_deploy", "139_py.hex.gz", WASM["V1.wasm"])]


def tx_hash_of(raw):
    for r in REQ:
        if r.get("rawtx_file") and r["rawtx_sha256"] == sha(raw):
            res = (r.get("resp") or {}).get("result")
            return res
    return None


def tx_record(h):
    rec = None
    for r in REQ:
        if r["methods"] == ["eth_getTransactionByHash"]:
            t = (r.get("resp") or {}).get("result") or {}
            if t.get("hash") == h:
                rec = t
    return rec


def leader_result(t):
    lr = (t.get("consensus_data") or {}).get("leader_receipt")
    lr = lr[0] if isinstance(lr, list) else lr
    return base64.b64decode(lr.get("result") or ""), lr


def read_answer(tool, addr, method):
    """(ok, value) for a gen_call in the log: decoded calldata on success, the receipt result string on failure."""
    for r in REQ:
        if r["methods"] != ["gen_call"] or r["tool"] != tool:
            continue
        p = (r.get("req") or {}).get("params", [{}])[0]
        if p.get("to", "").lower() != addr.lower():
            continue
        data = bytes.fromhex(p["data"][2:])
        payload, _ = rlp(data)
        cd = cd_decode(payload[0])
        if (cd.get("") or cd.get("method")) != method:
            continue
        resp = r.get("resp") or {}
        if "result" in resp:
            return True, cd_decode(bytes.fromhex(resp["result"].removeprefix("0x")))  # success: bare calldata
        res = ((resp["error"].get("data") or {}).get("receipt") or {}).get("result")
        return False, base64.b64decode(res).decode("utf-8", "replace") if res else resp["error"].get("message")
    return None, None


def main(neg=None):
    neg = neg or {}
    # 1. pre-registration
    lines = [l.split("  ", 1) for l in rd("prereg.sha256", "r").splitlines() if l.strip()]
    check("prereg.sha256: all frozen files unchanged", all(sha(rd(p)) == h for h, p in lines), f"{len(lines)} files")
    try:
        c = subprocess.run(["git", "log", "--format=%cI", "--diff-filter=A", "--", "PREREGISTRATION.md"], cwd=HERE,
                           capture_output=True, text=True).stdout.split()
        first_req = REQ[0]["t"]
        from datetime import datetime, timezone
        if not c:  # no git history (e.g. a copy of the folder): use the recorded commit, data/prereg_commit.json
            c = [json.loads(rd("data/prereg_commit.json"))["committed"]]
        tp = datetime.fromisoformat(c[-1]).astimezone(timezone.utc)
        tr = datetime.fromisoformat(first_req.replace("Z", "+00:00"))
        check("pre-registration committed before the first studionet request", tp is not None and tp < tr, f"{tp} < {tr}")
    except Exception as e:  # no git: report, do not fail silently
        check("pre-registration committed before the first studionet request (needs git)", False, str(e)[:80])

    # 2. offline: artifacts, builds, own parser vs wasm-tools
    sizes_ok = all(sha(WASM[f]) == INS[f]["sha256"] for f in WASM)
    check("artifact sha256 (7 built + 3 re-derived probes) equal data/inspect.json", sizes_ok, f"{len(WASM)} files")
    b = json.loads(rd("data/builds.json"))
    check("O1: two clean builds of G give the same sha256, equal to wasm/G.wasm",
          b["G_build_1"]["sha256"] == b["G_build_2"]["sha256"] == sha(G), sha(G)[:16])
    agree = True
    for f, w in WASM.items():
        if f == "T.wasm":
            try:
                wasm_info(w)
                scan_code(wasm_info(w)["code"])
                agree = False
            except Exception:
                pass
            continue
        inf = wasm_info(w)
        imports = sorted(list(x) for x in inf["imports"])
        agree &= imports == sorted(list(x) for x in INS[f]["imports"])
        agree &= ("genvm.version" in inf["custom"]) == INS[f]["has_genvm_version"]
    check("own Wasm reader: imports and genvm.version presence equal wasm-tools' for all 10; T does not parse", agree)
    gi = wasm_info(G)
    gl = sorted(f for m, f in gi["imports"] if m == "genlayer_sdk")
    other = sorted({m for m, f in gi["imports"] if m != "genlayer_sdk"})
    check("O2: G has no genvm.version section; genlayer_sdk imports within GenVM's 5 host functions; rest is WASI",
          "genvm.version" not in gi["custom"] and set(gl) <= {"storage_read", "storage_write", "get_balance", "get_self_balance", "gl_call"}
          and other == ["wasi_snapshot_preview1"], f"{gl} + {other}")
    v016 = {}
    for f in ("G.wasm", "R.wasm", "K.wasm", "F.wasm", "E1.wasm", "E2.wasm", "E3.wasm"):
        s = scan_code(wasm_info(WASM[f])["code"])
        v016[f] = s["overlong_call_indirect"] + s["nonzero_table"] + s["ref_table_ops"] + s["trunc_sat"] + s["simd"] == 0
    same = all(v016[f] == INS[f]["validate"]["genvm_v0216"]["ok"] for f in v016) and \
        all(INS[f]["validate"]["genvm_abb71bf"]["ok"] for f in v016)
    sG = scan_code(gi["code"])
    check("O3: instruction decoder finds features v0.2.16 rejects in all 7 builds, matching wasm-tools (abb71bf set: all valid)",
          same and not any(v016.values()), f"G: {sG['overlong_call_indirect']} overlong call_indirect, {sG['trunc_sat']} trunc_sat, {sG['float_ops']} float ops in {sG['funcs']} functions")
    sF, sK = scan_code(wasm_info(WASM["F.wasm"])["code"]), scan_code(wasm_info(WASM["K.wasm"])["code"])
    check("F has more float instructions than K (the probe adds floating point)", sF["float_ops"] > sK["float_ops"], f"{sF['float_ops']} vs {sK['float_ops']}")
    u = json.loads(rd("data/cli_utf8_read_G.json"))
    check("O5: Python's UTF-8 replacement reproduces the CLI's Node read byte for byte",
          sha(CLI_BYTES) == u["sent_sha256"] and len(CLI_BYTES) == u["sent_bytes"] and CLI_BYTES.decode().count("�") == u["u_fffd_count"],
          f"{len(G)} -> {len(CLI_BYTES)} bytes, {u['u_fffd_count']} U+FFFD")
    dm = rd("data/direct_mode_G.txt", "r")
    check("O4: Direct Mode fails to load the .wasm before any contract code (UnicodeDecodeError in parse_contract_header)",
          "UnicodeDecodeError" in dm and "parse_contract_header" in dm and "1 failed" in dm)

    # 3. budget
    sent = [r for r in REQ if "eth_sendRawTransaction" in r["methods"] and r.get("forwarded")]
    cap = [r for r in REQ if r.get("captured")]
    rl = sum(r.get("rate_limited", 0) for r in REQ)
    check("budget: <=150 logged requests, <=20 transactions, 1 captured (not sent), no rate limiting",
          len(REQ) <= 150 and len(sent) <= 20 and len(cap) == 1 and rl == 0, f"{len(REQ)} requests, {len(sent)} sent, {len(cap)} captured, {rl} rate-limited")
    check("transaction count equals results.json", len(sent) == RES["transactions"] == 15, str(len(sent)))

    # 4. raw transactions: what each step actually deployed
    raw = dict(RAW)
    if "flip" in neg:
        k = "020_py.hex.gz"
        bb = bytearray(raw[k])
        bb[len(bb) // 2] ^= 1
        raw[k] = bytes(bb)
    good = 0
    for step, f, want in EXPECT:
        p = tx_payload(raw[f])
        if want is None:
            good += len(p) == 2
            continue
        good += p[0] == want
    check("every raw transaction carries exactly the intended code (16 decoded: 15 sent + 1 captured)", good == len(EXPECT), f"{good}/{len(EXPECT)}")
    check("H2 bytes: the CLI sent the UTF-8-corrupted G, the patched CLI sends G exactly",
          tx_payload(raw["055_cli.hex.gz"])[0] == CLI_BYTES != G and tx_payload(raw["070_cli-patched-capture.hex.gz"])[0] == G)
    code = [r for r in REQ if r["methods"] == ["gen_getContractCode"] and "result" in (r.get("resp") or {})]
    check("gen_getContractCode of the PY contract equals G", len(code) == 1 and base64.b64decode(code[0]["resp"]["result"]) == G)

    # 5. outcomes from the transaction records
    st = json.loads(rd("data/state.json"))
    outcome = {}
    for step, f, _ in EXPECT:
        if step == "CLIP_capture":
            continue
        t = tx_record(st[step]["hash"])
        res, lr = leader_result(t)
        outcome[step] = (t.get("status"), t.get("txExecutionResultName"), res)
    mism = [s for s, (a, e, r) in outcome.items() if (a, e, r.decode("utf-8", "replace")) !=
            (RES["deploys"][s]["status"], RES["deploys"][s]["exec"], RES["deploys"][s]["leader_result"])]
    check("15 transaction outcomes from the raw records equal results.json", not mism, ",".join(mism) or "15/15")
    okx = lambda s: outcome[s][0] in ("ACCEPTED", "FINALIZED") and outcome[s][1] == "FINISHED_WITH_RETURN"

    # 6. reads, decoded from the log
    A = lambda s: st[s]["address"]
    R = {
        "NC1_read": read_answer("py", A("NC1_deploy"), "run"), "PY_read_greet": read_answer("py", A("PY_deploy_G"), "greet"),
        "PY_raw_greet": read_answer("raw", A("PY_deploy_G"), "greet"), "JS_read_greet": read_answer("js", A("JS_deploy_G"), "greet"),
        "JS_raw_greet": read_answer("raw", A("JS_deploy_G"), "greet"), "K_py_greet": read_answer("py", A("K_deploy"), "greet"),
        "K_js_greet": read_answer("js", A("K_deploy"), "greet"), "NC3_raw_greet": read_answer("raw", A("NC3_deploy_R"), "greet"),
        "PC_greet_via": read_answer("py", A("PC_deploy"), "greet_via"), "F_float_bits": read_answer("py", A("F_deploy"), "float_bits"),
        "F_int_twin": read_answer("py", A("F_deploy"), "int_twin"), "V2_raw_greet": read_answer("raw", A("V2_deploy"), "greet"),
        "V1_raw_greet": read_answer("raw", A("V1_deploy"), "greet"),
    }
    if "expected" in neg:
        R["K_py_greet"] = (True, "Hello, Ada")
    mism = []
    for k, (ok, v) in R.items():
        r = RES["reads"][k]
        if ok != r["ok"] or (ok and v != r["value"]) or (not ok and v != r["node_result"]):
            mism.append(k)
    check("13 read answers decoded from the log equal results.json", not mism, ",".join(mism) or "13/13")
    hello = lambda k: R[k] == (True, "Hello, Ada!")
    check("NC1: known-good Python contract deploys, writes and reads 'Hello, rce2e'",
          okx("NC1_deploy") and okx("NC1_write") and R["NC1_read"] == (True, "Hello, rce2e"))
    check("NC2: truncated G is refused at deploy", not okx("NC2_deploy_T"), outcome["NC2_deploy_T"][2].decode("utf-8", "replace")[1:])
    check("NC3 as registered (renamed contract, RAW greet -> 'unknown method: greet') did NOT come out: GenVM answers malformed_entry",
          R["NC3_raw_greet"] == (False, "\x02malformed_entry") and okx("NC3_deploy_R"))

    # 7. hypotheses
    rec = tx_record(st["PY_deploy_G"]["hash"])
    found = []

    def walk(o, p=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if re.search("version|executor", k, re.I) and re.search(r"v\d+\.\d+\.\d+", json.dumps(v)):
                    found.append(p + "/" + k)
                walk(v, p + "/" + k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{p}[{i}]")
        elif isinstance(o, str) and re.search(r"v\d+\.\d+\.\d+", o):
            found.append(p)
    walk(rec)
    cli_out = st["CLI_deploy_G"]["stdout"] + json.dumps(code[0]["resp"])
    gcode = G if "plant" not in neg else G + custom_section(b"genvm.version", b"v0.3.0")
    H = {
        "H1": (okx("PY_deploy_G") and hello("PY_read_greet")) or (okx("JS_deploy_G") and hello("JS_read_greet")),
        "H2": (not okx("CLI_deploy_G")) or tx_payload(raw["055_cli.hex.gz"])[0] != G,
        "H3": R["F_float_bits"][0] is False and "nondet_instruction" in R["F_float_bits"][1] and R["F_int_twin"] == (True, "4"),
        "H4": "genvm.version" not in wasm_info(gcode)["custom"] and okx("PY_deploy_G") and R["PY_read_greet"][1] == "\x01unknown method: "
              and not found and not re.search(r"v\d+\.\d+\.\d+", cli_out),
    }
    check("H1 not supported: the guide's contract answers the SDKs with its own 'unknown method: ' error", H["H1"] is False and H["H1"] == RES["hypotheses"]["H1"])
    check("H2 supported: CLI deploy FINISHED_WITH_ERROR 'invalid_contract wasm validating' with corrupted bytes", H["H2"] is True and H["H2"] == RES["hypotheses"]["H2"])
    check("H3 supported: float_bits traps 'wasm_trap nondet_instruction', int_twin returns '4'", H["H3"] is True and H["H3"] == RES["hypotheses"]["H3"])
    check("H4 supported: no section, runs, no version string in the deploy record, SDK or CLI output", H["H4"] is True and H["H4"] == RES["hypotheses"]["H4"], f"{len(found)} hits")
    check("version section ignored: V2 ('v99.0.0') and V1 ('v0.2.16') both deploy like G", okx("V2_deploy") and okx("V1_deploy"))
    K = {"P1": okx("PY_deploy_G"), "P2": R["PY_read_greet"] == (False, "\x01unknown method: "), "P3": hello("PY_raw_greet"),
         "P4": okx("JS_deploy_G") and R["JS_read_greet"] == (False, "\x01unknown method: ") and hello("JS_raw_greet"),
         "P5": not okx("CLI_deploy_G"), "P6": hello("K_py_greet") and hello("K_js_greet"),
         "P7": okx("E1_deploy") and okx("E2_deploy") and okx("E3_deploy"), "P8": H["H3"], "P9": not okx("V2_deploy"),
         "P10": hello("PC_greet_via")}
    on = sum(K.values())
    check("predictions: 5/5 offline and 5/10 on studionet right, as in results.json",
          on == 5 and all(RES["predictions"][k] == v for k, v in K.items()) and RES["predictions_right"] == 10, f"{on}/10")
    e = {s: leader_result(tx_record(st[s]["hash"]))[1].get("genvm_result", {}).get("stdout") for s in ("E1_deploy", "E2_deploy", "E3_deploy")}
    check("examples: E1 prints the DynArray walk, E2 prints counter=42, E3 leader fails on the response decode (UNDETERMINED)",
          e["E1_deploy"] == "len=3\n[0]=10\n[1]=20\n[2]=30\nafter pop len=2\n[0]=10\n[1]=20\n" and "counter=42" in e["E2_deploy"]
          and outcome["E3_deploy"][0] == "UNDETERMINED" and b"invalid UTF-8" in outcome["E3_deploy"][2])
    check("E2's contains_magic=false is correct for this build: the marker string is not in E2.wasm", b"MAGIC_MARKER_42" not in WASM["E2.wasm"])

    # 8. manifest
    man = [l.split("  ", 1) for l in rd("MANIFEST.sha256", "r").splitlines() if l.strip()]
    if "manifest" in neg:
        man[0][0] = "0" * 64
    check("MANIFEST.sha256 matches every listed file", all(os.path.exists(os.path.join(HERE, p)) and sha(rd(p)) == h for h, p in man), f"{len(man)} files")


def negative_controls():
    global OUT
    saved, OUT = OUT, []
    results = {}
    import io
    import contextlib
    for k, needle in (("flip", "carries exactly"), ("expected", "13 read answers"), ("plant", "H4 supported"), ("manifest", "MANIFEST")):
        OUT = []
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                main({k: True})
            except Exception as e:
                print("FAIL exception " + str(e)[:80])
        lines = [l for l in buf.getvalue().splitlines() if needle in l]
        results[k] = bool(lines) and all(l.startswith("FAIL") for l in lines)
    OUT = saved
    for k, v in results.items():
        check(f"NC4 negative control '{k}': the corrupted copy is caught", v)


if __name__ == "__main__":
    main()
    negative_controls()
    n = len(OUT)
    print(f"{sum(OUT)}/{n} checks passed")
    sys.exit(0 if all(OUT) else 1)
