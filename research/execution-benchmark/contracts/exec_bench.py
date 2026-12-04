# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ExecBench - one contract, one knob per workload dimension
=========================================================

Every public write varies exactly one thing a contract author controls, so that the receipt of
the transaction (time to acceptance, rounds, validator seats, fee buckets) can be compared with
the cheapest possible write, `noop()`.

    noop()                      baseline: one u256 counter increment
    store_blob(n)               rewrite one `str` field with n characters (large single value)
    tm_put(k)                   insert k new entries into a TreeMap[u256, str]   (many slots)
    arr_push(k)                 append k values to a DynArray[u256]              (many slots)
    tm_scan()                   read every TreeMap entry (deterministic read load on big state)
    fill(k, n)                  tm_put(k) + store_blob(n) in one call (builds a "fat" contract)
    echo(data)                  takes a large argument, stores only its length    (calldata)
    burn(iters)                 pure-Python integer loop                (deterministic compute)
    nd(k, kind, out_bytes)      k separate non-deterministic blocks, each under strict_eq:
                                    kind "web"  -> one GET of WEB_URL, result "status:length"
                                    kind "llm"  -> one exec_prompt with a one-word YES/NO answer
                                    kind "both" -> the GET and the prompt inside the same block
                                out_bytes pads each block's agreed output with a fixed string,
                                so the equivalence output grows without changing what is compared
    emit_self(k)                emits k messages back to this contract's noop() (on "accepted")

Non-deterministic results are reduced to small canonical values (status code, body length, one
word) so that honest validators agree; this benchmark is about workload, not equivalence
(see ../equivalence-benchmark for that). Caller errors start with [EXPECTED].
"""

from genlayer import *

WEB_URL = "https://example.com/"
MAX_K = 3
MAX_OUT = 16384
MAX_ITEMS = 2000
MAX_BLOB = 262144
MAX_ITERS = 5000000
KINDS = ("web", "llm", "both")
PROMPTS = (
    "Is the number 7 a prime number? Answer with one word: YES or NO.",
    "Is Paris the capital of France? Answer with one word: YES or NO.",
    "Is 10 smaller than 3? Answer with one word: YES or NO.",
)


def fail(msg: str):
    raise gl.vm.UserError("[EXPECTED] " + msg)


def bounded(x: int, lo: int, hi: int, name: str) -> int:
    v = int(x)
    if v < lo or v > hi:
        fail(f"{name} must be {lo}-{hi}")
    return v


def word(s) -> str:
    t = str(s or "").strip().upper()
    for w in ("YES", "NO"):
        if w in t:
            return w
    return "OTHER"


def pad(out_bytes: int) -> str:
    """Deterministic filler, identical on every node."""
    return "" if out_bytes <= 0 else "|" + ("0123456789abcdef" * (out_bytes // 16 + 1))[:out_bytes]


def lcg(iters: int, seed: int) -> int:
    x = seed & 0xFFFFFFFF
    for _ in range(iters):
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF
    return x


def web_part() -> str:
    r = gl.nondet.web.get(WEB_URL)
    return str(int(r.status)) + ":" + str(len(r.body or b""))


def llm_part(i: int) -> str:
    return word(gl.nondet.exec_prompt(PROMPTS[i % len(PROMPTS)]))


def block(kind: str, i: int, out_bytes: int) -> str:
    def run() -> str:
        if kind == "web":
            v = web_part()
        elif kind == "llm":
            v = llm_part(i)
        else:
            v = web_part() + "/" + llm_part(i)
        return v + pad(out_bytes)

    return gl.eq_principle.strict_eq(run)


class ExecBench(gl.Contract):
    calls: u256
    blob: str
    tm: TreeMap[u256, str]
    tm_size: u256
    arr: DynArray[u256]
    last: str

    def __init__(self):
        self.calls = u256(0)
        self.blob = ""
        self.tm_size = u256(0)
        self.last = ""

    def _tick(self) -> int:
        self.calls = u256(int(self.calls) + 1)
        return int(self.calls)

    def _put(self, k: int) -> int:
        start = int(self.tm_size)
        for i in range(start, start + k):
            self.tm[u256(i)] = "v" + str(i).rjust(31, "0")      # 32-character value
        self.tm_size = u256(start + k)
        return start + k

    def _blob(self, n: int) -> None:
        c = str(int(self.calls) % 10)                            # content changes every call
        self.blob = (c * n)[:n]

    @gl.public.write
    def noop(self) -> int:
        return self._tick()

    @gl.public.write
    def store_blob(self, n: int) -> int:
        n = bounded(n, 0, MAX_BLOB, "n")
        self._tick()
        self._blob(n)
        return len(self.blob)

    @gl.public.write
    def tm_put(self, k: int) -> int:
        k = bounded(k, 1, MAX_ITEMS, "k")
        self._tick()
        return self._put(k)

    @gl.public.write
    def arr_push(self, k: int) -> int:
        k = bounded(k, 1, MAX_ITEMS, "k")
        self._tick()
        base = len(self.arr)
        for i in range(k):
            self.arr.append(u256(base + i))
        return len(self.arr)

    @gl.public.write
    def tm_scan(self) -> int:
        self._tick()
        total = 0
        for _key, v in self.tm.items():
            total += len(v)
        return total

    @gl.public.write
    def fill(self, k: int, n: int) -> int:
        k = bounded(k, 1, MAX_ITEMS, "k")
        n = bounded(n, 0, MAX_BLOB, "n")
        self._tick()
        self._blob(n)
        return self._put(k)

    @gl.public.write
    def echo(self, data: str) -> int:
        self._tick()
        self.last = str(len(data))
        return len(data)

    @gl.public.write
    def burn(self, iters: int) -> int:
        iters = bounded(iters, 1, MAX_ITERS, "iters")
        return lcg(iters, self._tick())

    @gl.public.write
    def nd(self, k: int, kind: str, out_bytes: int) -> str:
        k = bounded(k, 0, MAX_K, "k")
        out_bytes = bounded(out_bytes, 0, MAX_OUT, "out_bytes")
        if kind not in KINDS:
            fail("kind must be one of " + ", ".join(KINDS))
        self._tick()
        parts = []
        for i in range(k):
            parts.append(block(kind, i, out_bytes)[:64])
        self.last = ",".join(parts)
        return self.last

    @gl.public.write
    def emit_self(self, k: int) -> int:
        k = bounded(k, 1, MAX_K, "k")
        self._tick()
        me = gl.get_contract_at(gl.message.contract_address)
        for _ in range(k):
            me.emit(on="accepted").noop()
        return k

    @gl.public.view
    def stats(self) -> dict:
        return {"calls": int(self.calls), "blob": len(self.blob), "tm": int(self.tm_size),
                "arr": len(self.arr), "last": self.last}
