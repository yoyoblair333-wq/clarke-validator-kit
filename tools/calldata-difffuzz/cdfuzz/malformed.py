"""C2 inputs: hand-built malformed families + seeded byte-level mutants of C1 encodings.

Every family is built from the spec encoder (specref.encode) and then broken in one stated way.
"""
import random

from cdfuzz import specref
from cdfuzz.ct import Addr
from cdfuzz.gen import rand_atom, rand_tree, rand_str

uleb = specref.enc_uleb


def _u(i):
    out = bytearray()
    uleb(i, out)
    return bytes(out)


def overlong(i, extra):
    """i as ULEB128 padded with `extra` redundant groups (0x80 ... 0x00)."""
    b = bytearray(_u(i))
    b[-1] |= 0x80
    b += b"\x80" * (extra - 1) + b"\x00"
    return bytes(b)


BAD_UTF8 = [b"\xff", b"\xc0\x80", b"\xc1\xbf", b"\xe0\x80\x80", b"\xed\xa0\x80", b"\xed\xbf\xbf", b"\xf4\x90\x80\x80",
            b"\xf8\x88\x80\x80\x80", b"\x80", b"\xe2\x82", b"a\xc3", b"\xf0\x9f\x98", b"\xfe\xff"]


def families(seed, per=40):
    rng = random.Random(seed)
    out = []

    def add(fam, b, note=""):
        out.append({"family": fam, "h": bytes(b).hex(), "note": note})

    for _ in range(per):
        # F1 overlong header on every kind of value (int, str, bytes, array, map, special)
        v = rng.choice([rng.randint(-10**6, 10**6), rand_str(rng, 8, surrogates=False), rng.randbytes(3), [1, 2],
                        {"a": 1}, None, True, False, Addr(rng.randbytes(20)), 0])
        enc = specref.encode(v)
        # re-encode the first ULEB (the header) overlong
        pos, code, sh = 0, 0, 0
        while True:
            c = enc[pos]
            code |= (c & 0x7F) << sh
            pos += 1
            sh += 7
            if not c & 0x80:
                break
        add("F01_overlong_header", overlong(code, rng.randint(1, 3)) + enc[pos:], repr(v)[:30])
        # F2 overlong map key length
        k = rand_str(rng, 5, surrogates=False)
        kb = k.encode()
        add("F02_overlong_keylen", _u((1 << 3) | 6) + overlong(len(kb), rng.randint(1, 2)) + kb + b"\x00")
        # F3 trailing bytes
        atom = rand_atom(rng)
        if isinstance(atom, str):
            atom = atom.encode("utf-8", "replace").decode("utf-8")
        add("F03_trailing", specref.encode(atom) + rng.randbytes(rng.randint(1, 4)))
        # F4 duplicate keys
        k = rand_str(rng, 4, surrogates=False)
        kb = k.encode()
        add("F04_dupkey", _u((2 << 3) | 6) + _u(len(kb)) + kb + b"\x00" + _u(len(kb)) + kb + b"\x10", k)
        # F5 unsorted keys (two distinct keys in descending byte order)
        a, b2 = sorted({rand_str(rng, 4, surrogates=False).encode() for _ in range(2)} | {b"zz", b"zzz"})[:2]
        add("F05_unsorted", _u((2 << 3) | 6) + _u(len(b2)) + b2 + b"\x00" + _u(len(a)) + a + b"\x00")
        # F6 invalid UTF-8 in a string value
        bad = rng.choice(BAD_UTF8)
        add("F06_badutf8_str", _u((len(bad) << 3) | 4) + bad, bad.hex())
        # F7 invalid UTF-8 in a map key
        bad = rng.choice(BAD_UTF8)
        add("F07_badutf8_key", _u((1 << 3) | 6) + _u(len(bad)) + bad + b"\x00", bad.hex())
        # F8 truncation of a valid encoding
        try:
            enc = specref.encode(rand_tree(rng, 3))
        except UnicodeEncodeError:   # a surrogate key: no valid encoding exists to truncate
            enc = b""
        if len(enc) > 1:
            add("F08_truncated", enc[:rng.randrange(0, len(enc))])
        # F9 reserved type 7 / unknown special atom
        add("F09_type7", _u((rng.randrange(0, 50) << 3) | 7))
        add("F09_badspecial", _u((rng.randrange(4, 300) << 3) | 0))
        # F10 truncated address
        add("F10_addr_short", b"\x18" + rng.randbytes(rng.randrange(0, 20)))
        # F11 container count larger than the bytes that follow
        add("F11_hugecount_arr", _u((rng.choice((1 << 20, 1 << 28, 1 << 32, 1 << 40, 1 << 60)) << 3) | 5))
        add("F11_hugecount_map", _u((rng.choice((1 << 20, 1 << 28, 1 << 32, 1 << 40, 1 << 60)) << 3) | 6))
        # F12 huge byte/str length, nothing after
        add("F12_hugelen", _u((rng.choice((1 << 20, 1 << 32, 1 << 53, 1 << 64)) << 3) | rng.choice((3, 4))))
    # F13 depth ladder around the Rust limit, arrays and maps, empty innermost and atom innermost
    for d in (127, 128, 129, 130, 256, 1000):
        for inner in (b"\x05", b"\x06", b"\x00"):
            add("F13_depth_arr", b"\x0d" * d + inner, "depth %d" % d)
            add("F13_depth_map", (b"\x0e\x00") * d + inner, "depth %d" % d)
    # F14 keys sorted by UTF-16 but not by code point / bytes (U+10000 before U+FFFD)
    k1, k2 = "\U00010000".encode(), "�".encode()
    add("F14_utf16_order", _u((2 << 3) | 6) + _u(len(k1)) + k1 + b"\x00" + _u(len(k2)) + k2 + b"\x00")
    # F15 overlong inside an int value body (multi-byte), and the 10-byte overlong zero
    add("F15_overlong_zero", b"\x80" * 9 + b"\x00")
    add("F15_overlong_int", overlong((300 << 3) | 1, 1))
    return out


def mutants(encodings, n, seed):
    """n seeded mutants of the given encodings (hex list): flip/set/insert/delete/truncate/dup-slice."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        src = bytearray(bytes.fromhex(rng.choice(encodings)))
        ops = []
        for _ in range(rng.choice((1, 1, 1, 2, 3))):
            op = rng.choice(("flip", "set", "ins", "del", "trunc", "dup"))
            L = len(src)
            if op == "flip" and L:
                j = rng.randrange(L)
                src[j] ^= 1 << rng.randrange(8)
            elif op == "set" and L:
                src[rng.randrange(L)] = rng.choice((0x00, 0x7F, 0x80, 0xFF, rng.randrange(256)))
            elif op == "ins":
                src.insert(rng.randrange(L + 1), rng.choice((0x00, 0x80, 0xFF, rng.randrange(256))))
            elif op == "del" and L:
                del src[rng.randrange(L)]
            elif op == "trunc" and L:
                del src[rng.randrange(L):]
            elif op == "dup" and L:
                a = rng.randrange(L)
                b = rng.randrange(a, min(L, a + 8) + 1)
                j = rng.randrange(L + 1)
                src[j:j] = src[a:b]
            ops.append(op)
        out.append({"family": "M_mutant", "h": bytes(src).hex(), "note": "+".join(ops)})
    return out
