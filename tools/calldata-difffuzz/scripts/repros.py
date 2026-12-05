#!/usr/bin/env python3
"""Minimised repros, re-run in a CLEAN Python venv (only `pip install genlayer-py==0.19.2`) and a CLEAN
npm project (only `npm install genlayer-js@2.2.0`), both created fresh under a temp dir, plus GenVM
std v0.3.0-rc7 through the adapter. Writes data/repros.json. Network needed for pip/npm only.

Each repro carries a hand-decoded hex walkthrough against the spec (README "Findings").
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

JS = r"""
import {abi} from "genlayer-js";
const {encode, decode} = abi.calldata;
const hex = (u) => Buffer.from(u).toString("hex");
const dec = (h) => { try { const v = decode(Uint8Array.from(Buffer.from(h, "hex")));
  return {ok: 1, v: JSON.stringify(v, (k, x) => typeof x === "bigint" ? x.toString() : x instanceof Map ? [...x] : x)}; }
  catch (e) { return {ok: 0, e: String(e.message)}; } };
console.log(JSON.stringify({
  D1_encode_lone_surrogate: hex(encode("\uD800")),
  D2_encode_map_surrogate_unsorted: hex(encode(new Map([["\uD800", 1n], ["", 2n]]))),
  D2_encode_map_surrogate_duplicate: hex(encode(new Map([["\uD800", 1n], ["\uDC00", 2n]]))),
  D3_decode_overlong_8900: dec("8900"),
  D3_decode_dupkey: dec("16016100016110"),
  D3_decode_unsorted: dec("16016200016100"),
  D3_decode_badutf8_0cff: dec("0cff"),
}));
"""

PY = r"""
import json
from genlayer_py.abi import calldata as c
out = {}
def t(name, f):
    try: out[name] = {"ok": 1, "v": repr(f())}
    except BaseException as e: out[name] = {"ok": 0, "e": "%s: %s" % (type(e).__name__, str(e)[:80])}
t("D1_encode_lone_surrogate", lambda: c.encode("\ud800").hex())
t("D3_decode_overlong_8900", lambda: c.decode(bytes.fromhex("8900")))
t("D3_decode_dupkey", lambda: c.decode(bytes.fromhex("16016100016110")))
t("D3_decode_unsorted", lambda: c.decode(bytes.fromhex("16016200016100")))
t("D3_decode_badutf8_0cff", lambda: c.decode(bytes.fromhex("0cff")))
t("E1_encode_bytearray", lambda: c.encode(bytearray(b"ab")).hex())
t("E1_encode_bytes", lambda: c.encode(b"ab").hex())
t("E1_roundtrip_bytes", lambda: c.encode(c.decode(c.encode(b"ab"))).hex())
print(json.dumps(out))
"""

GVM = [("D3_decode_overlong_8900", "8900"), ("D3_decode_dupkey", "16016100016110"),
       ("D3_decode_unsorted", "16016200016100"), ("D3_decode_badutf8_0cff", "0cff")]


def main():
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        venv = os.path.join(tmp, "venv")
        subprocess.run([sys.executable, "-m", "venv", venv], check=True)
        subprocess.run([os.path.join(venv, "bin", "pip"), "install", "-q", "genlayer-py==0.19.2"], check=True)
        p = subprocess.run([os.path.join(venv, "bin", "python"), "-I", "-c", PY], capture_output=True, text=True, check=True)
        res["clean_venv_genlayer_py_0.19.2"] = json.loads(p.stdout)
        node = os.path.join(tmp, "node")
        os.makedirs(node)
        open(os.path.join(node, "package.json"), "w").write('{"name":"r","private":true,"type":"module"}')
        subprocess.run(["npm", "install", "--no-audit", "--no-fund", "--silent", "genlayer-js@2.2.0"], cwd=node, check=True)
        open(os.path.join(node, "r.mjs"), "w").write(JS)
        p = subprocess.run(["node", "r.mjs"], cwd=node, capture_output=True, text=True, check=True)
        res["clean_npm_genlayer_js_2.2.0"] = json.loads(p.stdout)
    reqs = "".join(json.dumps({"id": n, "op": "d", "h": h}) + "\n" for n, h in GVM)
    reqs += json.dumps({"id": "D1_encode_lone_surrogate", "op": "e", "ct": "seda080;"}) + "\n"
    p = subprocess.run([os.path.join(ROOT, "work", "venv", "bin", "python"), "-I", os.path.join(ROOT, "cdfuzz", "pyworker.py"),
                        "genvm-py-std@v0.3.0-rc7", os.path.join(ROOT, "work", "src")], input=reqs, capture_output=True,
                       text=True, check=True)
    res["genvm_py_std_v0.3.0-rc7"] = {json.loads(x)["id"]: json.loads(x) for x in p.stdout.splitlines()}
    json.dump(res, open(os.path.join(ROOT, "data", "repros.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
