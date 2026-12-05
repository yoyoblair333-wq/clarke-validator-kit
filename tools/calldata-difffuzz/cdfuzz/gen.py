"""C1 value generator (seeded). Every value is built from Python natives + ct.Addr and written as CT.

Strata and their shares of N (fixed before the run, see data/prereg.json):
  int_edge 15%   +-2^k + d, k in 0..300, d in -3..3 (covers +-2^256 and the 7-bit ULEB boundaries)
  int_rand 10%   random sign, random bit length 0..320
  str      14%   ASCII / BMP / astral / mixed, 6% of them with lone surrogates
  bytes     6%   random bytes, half of them equal to the UTF-8 of a generated string (bytes vs str)
  bytes_str 2%   [s, s.encode()] pairs in one array: same content, two types
  addr      3%   Address
  atom      3%   None / True / False
  empty     2%   [], {}, b"", "", [[]], {"": {}}, {"": []}
  array    14%   nested arrays (depth <= 6) of any of the above
  map      23%   nested maps (depth <= 6), keys from a pool built to stress ordering (see KEYS)
  call      7.5% {"": method, "args": [...], "kwargs": {...}} (the shape SDKs send)
  deep      0.5% one chain of arrays or maps of depth in DEEP
A lone surrogate is never placed directly after a high surrogate, so every string means the same
thing in Python (code points) and JavaScript (UTF-16).
"""
import random

from cdfuzz import ct
from cdfuzz.ct import Addr

DEEP = (1, 2, 64, 100, 126, 127, 128, 129, 130, 200, 500, 990, 1000, 1001, 2000)
STRATA = (("int_edge", 0.15), ("int_rand", 0.10), ("str", 0.14), ("bytes", 0.06), ("bytes_str", 0.02),
          ("addr", 0.03), ("atom", 0.03), ("empty", 0.02), ("array", 0.14), ("map", 0.23), ("call", 0.075),
          ("deep", 0.005))

# Keys chosen so that sorting by bytes, code points and UTF-16 units disagree in places:
# U+FF61/U+FFFD/U+E000 (BMP above the surrogate block) vs U+10000/U+1F600 (astral, UTF-16 D8xx).
KEY_SPECIAL = ["", "a", "a\x00", "ab", "A", "Z", "_", "args", "kwargs", "\x7f", "\x80", "ÿ", "Ā",
               "߿", "ࠀ", "퟿", "", "｡", "�", "￿", "\U00010000", "\U0001f600",
               "\U0010ffff", "a", "a\U00010000", "��", "\U00010000a", "key", "Key", "kéy", "ḱey"]
LONE = ["\ud800", "\udbff", "\udc00", "\udfff"]


def _cp(rng, kind):
    if kind == "ascii":
        return chr(rng.randrange(0x00, 0x80))
    if kind == "bmp":
        while True:
            c = rng.randrange(0x80, 0x10000)
            if not 0xD800 <= c <= 0xDFFF:
                return chr(c)
    if kind == "astral":
        return chr(rng.randrange(0x10000, 0x110000))
    raise ValueError(kind)


def rand_str(rng, maxlen=24, surrogates=None):
    kind = rng.choice(("ascii", "ascii", "bmp", "astral", "mixed"))
    n = rng.choice((0, 1, 2, 3, rng.randrange(0, maxlen + 1)))
    out = []
    for _ in range(n):
        out.append(_cp(rng, rng.choice(("ascii", "bmp", "astral")) if kind == "mixed" else kind))
    if surrogates if surrogates is not None else rng.random() < 0.06:
        for _ in range(rng.randint(1, 3)):
            i = rng.randrange(0, len(out) + 1)
            out.insert(i, rng.choice(LONE))
        # never a high surrogate directly followed by a low one (would be one char in JS)
        fixed = []
        for c in out:
            if fixed and "\ud800" <= fixed[-1] <= "\udbff" and "\udc00" <= c <= "\udfff":
                fixed.append("x")
            fixed.append(c)
        out = fixed
    return "".join(out)


def rand_int(rng, edge):
    if edge:
        k = rng.randrange(0, 301)
        if rng.random() < 0.25:
            k = rng.choice((7, 14, 21, 53, 60, 61, 63, 64, 127, 128, 255, 256, 257))
        v = (1 << k) + rng.randint(-3, 3)
        return -v if rng.random() < 0.5 else v
    bits = rng.randrange(0, 321)
    v = rng.getrandbits(bits) if bits else 0
    return -v if rng.random() < 0.5 else v


def rand_key(rng):
    r = rng.random()
    if r < 0.45:
        return rng.choice(KEY_SPECIAL)
    if r < 0.48:
        return rand_str(rng, 6, surrogates=True)
    return rand_str(rng, 10, surrogates=False)


def rand_atom(rng):
    k = rng.random()
    if k < 0.3:
        return rand_int(rng, rng.random() < 0.5)
    if k < 0.55:
        return rand_str(rng)
    if k < 0.7:
        return rng.randbytes(rng.randrange(0, 40))
    if k < 0.78:
        return Addr(rng.randbytes(20))
    return rng.choice((None, True, False, 0, -1, "", b""))


def rand_tree(rng, depth, kind=None):
    kind = kind or rng.choice(("array", "map", "atom", "atom"))
    if depth <= 0 or kind == "atom":
        return rand_atom(rng)
    n = rng.choice((0, 1, 2, 3, rng.randrange(0, 8)))
    if kind == "array":
        return [rand_tree(rng, depth - 1) for _ in range(n)]
    d = {}
    for _ in range(n):
        d[rand_key(rng)] = rand_tree(rng, depth - 1)
    items = list(d.items())
    rng.shuffle(items)          # encoders must sort; feed them unsorted
    return dict(items)


def deep_value(rng, depth, kind):
    leaf = rand_atom(rng)
    v = leaf
    for _ in range(depth):
        v = [v] if kind == "array" else {rng.choice(("", "a", "k")): v}
    return v


def one(rng, stratum):
    if stratum == "int_edge":
        return rand_int(rng, True), 0
    if stratum == "int_rand":
        return rand_int(rng, False), 0
    if stratum == "str":
        return rand_str(rng, 40), 0
    if stratum == "bytes":
        return (rand_str(rng, 20, surrogates=False).encode("utf-8") if rng.random() < 0.5
                else rng.randbytes(rng.randrange(0, 70))), 0
    if stratum == "bytes_str":
        s = rand_str(rng, 20, surrogates=False)
        return [s, s.encode("utf-8")], 1
    if stratum == "addr":
        return Addr(rng.randbytes(20)), 0
    if stratum == "atom":
        return rng.choice((None, True, False)), 0
    if stratum == "empty":
        return rng.choice(([], {}, b"", "", [[]], {"": {}}, {"": []}, [{}, []])), 1
    if stratum in ("array", "map"):
        d = rng.randint(1, 6)
        return rand_tree(rng, d, stratum), d
    if stratum == "call":
        args = [rand_tree(rng, rng.randint(0, 3)) for _ in range(rng.randrange(0, 5))]
        kw = {rand_key(rng): rand_tree(rng, rng.randint(0, 3)) for _ in range(rng.randrange(0, 4))}
        obj = {"": rand_str(rng, 12, surrogates=False) or "m"}
        if args:
            obj["args"] = args
        if kw:
            obj["kwargs"] = kw
        return obj, 4
    if stratum == "deep":
        d = rng.choice(DEEP)
        return deep_value(rng, d, rng.choice(("array", "map"))), d
    raise ValueError(stratum)


def generate(n, seed):
    """Yield dicts {id, stratum, depth, ct}. Stratum counts are exact (largest remainder)."""
    rng = random.Random(seed)
    counts = {s: int(n * w) for s, w in STRATA}
    rest = n - sum(counts.values())
    for s, _ in sorted(STRATA, key=lambda x: -x[1])[:rest]:
        counts[s] += 1
    plan = [s for s, _ in STRATA for _ in range(counts[s])]
    rng.shuffle(plan)
    for i, s in enumerate(plan):
        v, d = one(rng, s)
        yield {"id": i, "stratum": s, "depth": d, "ct": ct.dumps(v)}
