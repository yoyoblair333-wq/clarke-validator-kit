"""Derive T (G minus its last 100 bytes) and V1/V2 (G plus a `genvm.version` custom section).

    python3 -I scripts/derive.py wasm/
"""
import os
import sys


def leb(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def custom_section(name, data):
    body = leb(len(name)) + name + data
    return b"\x00" + leb(len(body)) + body


def main(d):
    g = open(os.path.join(d, "G.wasm"), "rb").read()
    open(os.path.join(d, "T.wasm"), "wb").write(g[:-100])
    open(os.path.join(d, "V1.wasm"), "wb").write(g + custom_section(b"genvm.version", b"v0.2.16"))
    open(os.path.join(d, "V2.wasm"), "wb").write(g + custom_section(b"genvm.version", b"v99.0.0"))


if __name__ == "__main__":
    main(sys.argv[1])
