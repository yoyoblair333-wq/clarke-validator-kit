#!/usr/bin/env python3
"""Deviation D3: build contracts/py_support_probe_v2.py from the frozen v1 contract.

    python3 -I scripts/build_probe_v2.py

v1 behaviour() stops the interpreter (wasm trap "indirect call type mismatch") in B17 at the
WEBP and GIF round trips (data/diagnose/wasi_diagnose.json): decoding WebP and encoding GIF trap,
encoding WebP and decoding GIF do not. v2 differs from v1 only in B17: the two round trips are
replaced by the two halves that do not trap (webp_encode, gif_decode, the latter on a GIF saved
by Pillow 11.3.0 under CPython), and the two halves that trap are recorded as not run.
Every other line, including NAMES and imports(), is unchanged; the script checks that.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GIF_B64 = "R0lGODdhBAAEAIEAAAoUHgAAAAAAAAAAACwAAAAABAAEAAAICQABCBxIsCCAgAA7"

SUBS = [
    ('    _run(f, "webp_roundtrip", _rt("WEBP"))\n    _run(f, "gif_roundtrip", _rt("GIF"))\n',
     '    def _enc(fmt):\n'
     '        def g():\n'
     '            b = io.BytesIO()\n'
     '            Image.new("RGB", (4, 4), (10, 20, 30)).save(b, fmt)\n'
     '            return [fmt, len(b.getvalue())]\n'
     '        return g\n'
     '\n'
     '    def _gif_dec():\n'
     '        im = Image.open(io.BytesIO(base64.b64decode("' + GIF_B64 + '")))\n'
     '        im.load()\n'
     '        return [im.format, im.mode, list(im.size)]\n'
     '    _run(f, "webp_encode", _enc("WEBP"))\n'
     '    _run(f, "gif_decode", _gif_dec)\n'
     '    f["webp_decode"] = "<not run in v2: stops the interpreter (D2)>"\n'
     '    f["gif_encode"] = "<not run in v2: stops the interpreter (D2)>"\n'),
    ('        self.label = "genvm-python-support probe v1"', '        self.label = "genvm-python-support probe v2"'),
    ('"""PySupportProbe: which Python modules', '"""PySupportProbe v2 (B17 split, see scripts/build_probe_v2.py): which Python modules'),
]

src = open(os.path.join(ROOT, "contracts", "py_support_probe.py"), encoding="utf-8").read()
out = src
for old, new in SUBS:
    assert out.count(old) == 1, old[:60]
    out = out.replace(old, new)
open(os.path.join(ROOT, "contracts", "py_support_probe_v2.py"), "w", encoding="utf-8").write(out)
a, b = src.splitlines(), out.splitlines()
print("v1 lines", len(a), "v2 lines", len(b))
