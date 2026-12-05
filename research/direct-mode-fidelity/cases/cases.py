"""
Pre-registered case list for the Direct Mode fidelity suite.

Each case is one micro-contract plus one call. The same contract source is run
  * in genlayer-test Direct Mode (host CPython, in-memory), and
  * on studionet (GenVM), deployed fresh for this case,
and the outcome is compared field by field (see PREREG.md for the rules).

This file is data. `build.py` turns it into contracts/v02/<ID>.py (runner hash that
studionet accepts) and contracts/v03/<ID>.py (the GenVM v0.3 SDK layout that
genlayer-test 0.30.x Direct Mode loads).

Prediction keys:
  predict      "match" or "diverge" for arm A (genlayer-test 0.29.2, same runner hash as studionet)
  fields       which comparison field(s) are expected to differ when "diverge"
  why          one-line reason, written before any run
"""

LIC_URL = ("https://raw.githubusercontent.com/genlayerlabs/genvm/"
           "abb71bf891695b737e6a4f5211f4740a3b25543d/LICENSE")
WARP = "2024-06-15T12:00:00Z"

# nondet helper snippet used by several cases: leader/validator wrapper
ACCEPT = "lambda _r: True"

CASES = [
    # ------------------------------------------------------------------ negative controls
    dict(id="CTL01", cat="control", title="integer arithmetic",
         methods='''
    @gl.public.write
    def run(self) -> int:
        self.n = u256(2 + 3)
        return 2 + 3
''', call=dict(method="run"), predict="match", why="plain deterministic code"),
    dict(id="CTL02", cat="control", title="string building",
         methods='''
    @gl.public.write
    def run(self) -> str:
        s = "-".join(str(i * i) for i in range(6))
        self.log = s
        return s
''', call=dict(method="run"), predict="match", why="plain deterministic code"),
    dict(id="CTL03", cat="control", title="TreeMap insert and read",
         fields="    k: TreeMap[str, str]\n",
         methods='''
    @gl.public.write
    def run(self) -> str:
        self.k["a"] = "1"
        self.k["b"] = "2"
        return self.k["a"] + self.k["b"]
''', dump='"|".join(f"{a}={b}" for a, b in self.k.items()) + "|" + str(self.n)',
         call=dict(method="run"), predict="match", why="plain deterministic storage"),
    dict(id="CTL04", cat="control", title="u256 storage arithmetic",
         methods='''
    @gl.public.write
    def run(self) -> int:
        self.n = u256(self.n + 41)
        self.n = u256(self.n * 3)
        return int(self.n)
''', call=dict(method="run"), predict="match", why="plain deterministic storage"),
    dict(id="CTL05", cat="control", title="DynArray append",
         fields="    a: DynArray[u64]\n",
         methods='''
    @gl.public.write
    def run(self) -> list:
        for x in (3, 4, 5):
            self.a.append(u64(x))
        return [len(self.a), sum(int(x) for x in self.a)]
''', dump='",".join(str(x) for x in self.a)',
         call=dict(method="run"), predict="match", why="plain deterministic storage"),
    dict(id="CTL06", cat="control", title="sorted list return",
         methods='''
    @gl.public.write
    def run(self) -> list:
        return sorted([5, 3, 9, 1])
''', call=dict(method="run"), predict="match", why="plain deterministic code"),
    dict(id="CTL07", cat="control", title="dict return",
         methods='''
    @gl.public.write
    def run(self) -> dict:
        return {"y": "z", "x": [1, 2]}
''', call=dict(method="run"), predict="match", why="plain dict with str keys"),
    dict(id="CTL08", cat="control", title="bytes argument echo",
         methods='''
    @gl.public.write
    def run(self, b: bytes) -> bytes:
        self.log = b.hex()
        return b
''', call=dict(method="run", args=[{"$bytes": "00ff10"}]), predict="match", why="calldata bytes"),
    dict(id="CTL09", cat="control", title="unicode string echo",
         methods='''
    @gl.public.write
    def run(self, s: str) -> str:
        self.log = s
        return s
''', call=dict(method="run", args=["h\u00e9llo \u2713 \u4e16\u754c"]), predict="match", why="calldata str"),
    dict(id="CTL10", cat="control", title="big integer echo",
         methods='''
    @gl.public.write
    def run(self, x: int) -> int:
        self.log = str(x)
        return x
''', call=dict(method="run", args=[2 ** 200]), predict="match", why="calldata bigint"),

    # ------------------------------------------------------------------ built-in exceptions (no writes)
    dict(id="EXC01", cat="builtin-exception", title="ValueError",
         methods='''
    @gl.public.write
    def run(self) -> None:
        raise ValueError("dmf-value-error")
''', call=dict(method="run"), predict="match",
         why="both fail; Direct raises ValueError, GenVM ends in VM error (message retention recorded separately)"),
    dict(id="EXC02", cat="builtin-exception", title="ZeroDivisionError",
         methods='''
    @gl.public.write
    def run(self) -> int:
        return 1 // int(self.n)
''', call=dict(method="run"), predict="match", why="both fail with a VM-level error"),
    dict(id="EXC03", cat="builtin-exception", title="custom Exception subclass",
         imports="class DmfError(Exception):\n    pass\n",
         methods='''
    @gl.public.write
    def run(self) -> None:
        raise DmfError("dmf-custom")
''', call=dict(method="run"), predict="match", why="both fail with a VM-level error"),

    # ------------------------------------------------------------------ atomicity: state written before a failure
    dict(id="ROLL01", cat="rollback", title="write then UserError",
         methods='''
    @gl.public.write
    def run(self) -> None:
        self.n = u256(7)
        self.log = "written"
        raise gl.vm.UserError("dmf-rollback")
''', call=dict(method="run"), predict="diverge", expect=["storage"],
         why="GenVM discards the failed transaction's writes; Direct writes straight into the in-memory store with no rollback"),
    dict(id="ROLL02", cat="rollback", title="write then ValueError",
         methods='''
    @gl.public.write
    def run(self) -> None:
        self.n = u256(7)
        self.log = "written"
        raise ValueError("dmf-after-write")
''', call=dict(method="run"), predict="diverge", expect=["storage"], why="as ROLL01"),
    dict(id="ROLL03", cat="rollback", title="TreeMap insert then UserError",
         fields="    k: TreeMap[str, str]\n",
         methods='''
    @gl.public.write
    def run(self) -> None:
        self.k["paid"] = "yes"
        raise gl.vm.UserError("dmf-rollback-map")
''', dump='"|".join(f"{a}={b}" for a, b in self.k.items())',
         call=dict(method="run"), predict="diverge", expect=["storage"], why="as ROLL01"),
    dict(id="ROLL04", cat="rollback", title="write then user_error_immediate",
         methods='''
    @gl.public.write
    def run(self) -> None:
        self.n = u256(9)
        gl.advanced.user_error_immediate("dmf-immediate-after-write")
''', call=dict(method="run"), predict="diverge", expect=["storage"], why="as ROLL01", v03=False),

    # ------------------------------------------------------------------ UserError vs VMError
    dict(id="UERR01", cat="usererror-vmerror", title="UserError without writes",
         methods='''
    @gl.public.write
    def run(self) -> None:
        raise gl.vm.UserError("dmf-user-error")
''', call=dict(method="run"), predict="match", why="rollback with the same message on both sides"),
    dict(id="UERR02", cat="usererror-vmerror", title="user_error_immediate without writes",
         methods='''
    @gl.public.write
    def run(self) -> None:
        gl.advanced.user_error_immediate("dmf-immediate")
''', call=dict(method="run"), predict="match", why="rollback with the same message", v03=False),
    dict(id="UERR03", cat="usererror-vmerror", title="sys.exit(0) inside a method",
         imports="import sys\n",
         methods='''
    @gl.public.write
    def run(self) -> int:
        sys.exit(0)
''', call=dict(method="run"), predict="match",
         why="both stop without a return value; expected VM-level error on both (low confidence)"),

    # ------------------------------------------------------------------ integer widths
    dict(id="OVF01", cat="int-overflow", title="store u256(2**256)",
         methods='''
    @gl.public.write
    def run(self) -> None:
        self.n = u256(2 ** 256)
''', call=dict(method="run"), predict="match", why="same storage encoder rejects it on both sides"),
    dict(id="OVF02", cat="int-overflow", title="u256 arithmetic leaves the range in a return",
         methods='''
    @gl.public.write
    def run(self) -> int:
        self.n = u256(2 ** 256 - 1)
        return self.n + 1
''', call=dict(method="run"), predict="match", why="u256 is a plain int alias; calldata ints are unbounded"),

    # ------------------------------------------------------------------ floats
    dict(id="FLT01", cat="float", title="return a float",
         methods='''
    @gl.public.write
    def run(self) -> float:
        return 0.5
''', call=dict(method="run"), predict="diverge", expect=["outcome"],
         why="calldata has no float type: GenVM cannot encode the return; Direct hands the raw float to the test"),
    dict(id="FLT02", cat="float", title="float arithmetic as text",
         methods='''
    @gl.public.write
    def run(self) -> str:
        return repr(0.1 + 0.2)
''', call=dict(method="run"), predict="match", why="IEEE-754 double on both sides"),
    dict(id="FLT03", cat="float", title="transcendental functions as text",
         imports="import math\n",
         methods='''
    @gl.public.write
    def run(self) -> str:
        xs = [math.exp(1.1), math.sin(0.5), math.log(3.7), math.sqrt(2.0), math.atan2(1.0, 3.0), 1.7 ** 0.3]
        return "|".join(repr(x) for x in xs)
''', call=dict(method="run"), predict="match", why="expected same results (low confidence: libm vs WASI libm)"),
    dict(id="FLT04", cat="float", title="return NaN",
         methods='''
    @gl.public.write
    def run(self) -> float:
        return float("nan")
''', call=dict(method="run"), predict="diverge", expect=["outcome"], why="as FLT01"),

    # ------------------------------------------------------------------ recursion
    dict(id="REC01", cat="recursion", title="recursion 5000 deep at the default limit",
         imports="def _down(k):\n    return 0 if k == 0 else 1 + _down(k - 1)\n",
         methods='''
    @gl.public.write
    def run(self) -> int:
        return _down(5000)
''', call=dict(method="run"), predict="match", why="RecursionError on both sides"),
    dict(id="REC02", cat="recursion", title="limit raised, recursion 100000 deep",
         imports="import sys\ndef _down(k):\n    return 0 if k == 0 else 1 + _down(k - 1)\n",
         methods='''
    @gl.public.write
    def run(self) -> int:
        sys.setrecursionlimit(200000)
        return _down(100000)
''', call=dict(method="run"), predict="diverge", expect=["outcome"],
         why="host CPython has a large stack; the GenVM interpreter is expected to run out of stack or memory"),

    # ------------------------------------------------------------------ large values / memory
    dict(id="BIG01", cat="large-return", title="return a 2 MB string",
         methods='''
    @gl.public.write
    def run(self) -> str:
        return "x" * 2_000_000
''', call=dict(method="run"), predict="match", why="no result size limit expected at 2 MB"),
    dict(id="BIG02", cat="large-return", title="allocate 1 GiB then return its length",
         methods='''
    @gl.public.write
    def run(self) -> int:
        b = bytearray(1024 * 1024 * 1024)
        return len(b)
''', call=dict(method="run"), predict="diverge", expect=["outcome"],
         why="GenVM caps linear memory; the host has no such cap"),

    # ------------------------------------------------------------------ hash / set order / randomness
    dict(id="HASH01", cat="hash-set-order", title="hash() of a str",
         methods='''
    @gl.public.write
    def run(self) -> int:
        return hash("genlayer")
''', call=dict(method="run"), predict="diverge", expect=["value"],
         why="host CPython randomises str hashing per process; GenVM fixes it"),
    dict(id="HASH02", cat="hash-set-order", title="iteration order of a set of str",
         methods='''
    @gl.public.write
    def run(self) -> list:
        return list({"alpha", "beta", "gamma", "delta", "epsilon"})
''', call=dict(method="run"), predict="diverge", expect=["value"], why="order follows the str hash"),
    dict(id="HASH03", cat="hash-set-order", title="random.randint",
         imports="import random\n",
         methods='''
    @gl.public.write
    def run(self) -> int:
        return random.randint(0, 10 ** 9)
''', call=dict(method="run"), predict="diverge", expect=["value"], why="host seeds from the OS; GenVM is deterministic"),

    # ------------------------------------------------------------------ time (Direct warps to 2024-06-15T12:00:00Z)
    dict(id="TIME01", cat="datetime-warp", title="datetime.now(UTC) equals the message datetime",
         imports="import datetime\n",
         methods='''
    @gl.public.write
    def run(self) -> bool:
        md = datetime.datetime.fromisoformat(str(gl.message_raw["datetime"]).replace("Z", "+00:00"))
        now = datetime.datetime.now(datetime.timezone.utc)
        return abs((now - md).total_seconds()) < 1.0
''', call=dict(method="run"), direct=dict(warp=WARP), predict="match",
         why="Direct patches datetime.now to the warped time; GenVM's clock is the transaction time"),
    dict(id="TIME02", cat="datetime-warp", title="time.time() agrees with the message datetime",
         imports="import datetime\nimport time\n",
         methods='''
    @gl.public.write
    def run(self) -> bool:
        md = datetime.datetime.fromisoformat(str(gl.message_raw["datetime"]).replace("Z", "+00:00"))
        return abs(time.time() - md.timestamp()) < 5.0
''', call=dict(method="run"), direct=dict(warp=WARP), predict="diverge", expect=["value"],
         why="warp patches datetime.datetime only; time.time() still reads the host clock"),
    dict(id="TIME03", cat="datetime-warp", title="date.today() agrees with the message date",
         imports="import datetime\n",
         methods='''
    @gl.public.write
    def run(self) -> bool:
        md = datetime.datetime.fromisoformat(str(gl.message_raw["datetime"]).replace("Z", "+00:00"))
        return datetime.date.today() == md.date()
''', call=dict(method="run"), direct=dict(warp=WARP), predict="diverge", expect=["value"],
         why="datetime.date is not patched by warp"),
    dict(id="TIME04", cat="datetime-warp", title="datetime.utcnow() agrees with the message datetime",
         imports="import datetime\nimport warnings\nwarnings.simplefilter('ignore')\n",
         methods='''
    @gl.public.write
    def run(self) -> bool:
        md = datetime.datetime.fromisoformat(str(gl.message_raw["datetime"]).replace("Z", "+00:00"))
        u = datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc)
        return abs((u - md).total_seconds()) < 5.0
''', call=dict(method="run"), direct=dict(warp=WARP), predict="diverge", expect=["value"],
         why="warp overrides now() only; utcnow() reads the host clock"),

    # ------------------------------------------------------------------ storage types
    dict(id="STO01", cat="storage-types", title="dataclass in storage",
         imports="import dataclasses\n@allow_storage\n@dataclasses.dataclass\nclass P:\n    x: u64\n    s: str\n",
         fields="    p: P\n",
         methods='''
    @gl.public.write
    def run(self) -> str:
        self.p = P(x=u64(3), s="q")
        return f"{self.p.x}{self.p.s}"
''', dump='f"{self.p.x}|{self.p.s}"', call=dict(method="run"), predict="match", why="same storage code"),
    dict(id="STO02", cat="storage-types", title="return the TreeMap object",
         fields="    k: TreeMap[str, u64]\n",
         methods='''
    @gl.public.write
    def run(self) -> dict:
        self.k["a"] = u64(1)
        self.k["b"] = u64(2)
        return self.k
''', dump='"|".join(f"{a}={b}" for a, b in self.k.items())',
         call=dict(method="run"), predict="diverge", expect=["value"],
         why="GenVM encodes it as a dict; Direct returns the live storage object"),
    dict(id="STO03", cat="storage-types", title="return the DynArray object",
         fields="    a: DynArray[u64]\n",
         methods='''
    @gl.public.write
    def run(self) -> list:
        self.a.append(u64(1))
        self.a.append(u64(2))
        return self.a
''', dump='",".join(str(x) for x in self.a)',
         call=dict(method="run"), predict="diverge", expect=["value"],
         why="GenVM encodes it as a list; Direct returns the live storage object"),
    dict(id="STO04", cat="storage-types", title="return a stored dataclass",
         imports="import dataclasses\n@allow_storage\n@dataclasses.dataclass\nclass P:\n    x: u64\n    s: str\n",
         fields="    p: P\n",
         methods='''
    @gl.public.write
    def run(self) -> dict:
        self.p = P(x=u64(3), s="q")
        return self.p
''', dump='f"{self.p.x}|{self.p.s}"', call=dict(method="run"), predict="diverge", expect=["value"],
         why="GenVM encodes dataclasses as dicts; Direct returns the object"),

    # ------------------------------------------------------------------ return encoding
    dict(id="RET01", cat="return-encoding", title="return a tuple",
         methods='''
    @gl.public.write
    def run(self) -> tuple:
        return (1, 2)
''', call=dict(method="run"), predict="diverge", expect=["value"], why="tuple becomes a list in calldata"),
    dict(id="RET02", cat="return-encoding", title="return a dict with int keys",
         methods='''
    @gl.public.write
    def run(self) -> dict:
        return {1: "a"}
''', call=dict(method="run"), predict="diverge", expect=["outcome"], why="calldata maps need str keys"),
    dict(id="RET03", cat="return-encoding", title="return a set",
         methods='''
    @gl.public.write
    def run(self) -> set:
        return {"a"}
''', call=dict(method="run"), predict="diverge", expect=["outcome"], why="a set is not a calldata type"),
    dict(id="RET04", cat="return-encoding", title="return an Address",
         methods='''
    @gl.public.write
    def run(self) -> Address:
        return Address("0x" + "ab" * 20)
''', call=dict(method="run"), predict="match", why="Address is a calldata type"),
    dict(id="RET05", cat="return-encoding", title="return a plain object",
         imports="class Box:\n    def __init__(self, v):\n        self.v = v\n",
         methods='''
    @gl.public.write
    def run(self) -> object:
        return Box(1)
''', call=dict(method="run"), predict="diverge", expect=["outcome"], why="not encodable"),

    # ------------------------------------------------------------------ calldata edge values
    dict(id="CALL01", cat="calldata-edges", title="2**256+5 passed to a u256 parameter",
         methods='''
    @gl.public.write
    def run(self, x: u256) -> int:
        self.log = str(x)
        return x
''', call=dict(method="run", args=[2 ** 256 + 5]), predict="match", why="annotations are not enforced on either side"),
    dict(id="CALL02", cat="calldata-edges", title="empty str and empty bytes",
         methods='''
    @gl.public.write
    def run(self, xs: list) -> list:
        self.log = repr(xs)
        return xs
''', call=dict(method="run", args=[["", {"$bytes": ""}]]), predict="match", why="calldata round trip on both sides"),
    dict(id="CALL03", cat="calldata-edges", title="too many positional arguments",
         methods='''
    @gl.public.write
    def run(self, x: int) -> int:
        return x
''', call=dict(method="run", args=[1, 2]), predict="match", why="TypeError on both sides"),

    # ------------------------------------------------------------------ method dispatch rules
    dict(id="DISP01", cat="dispatch", title="call an undecorated method",
         methods='''
    def helper(self) -> str:
        self.log = "helper-ran"
        return "helper"
''', call=dict(method="helper"), predict="diverge", expect=["outcome", "storage"],
         why="GenVM refuses calls to non-public methods; the Direct proxy forwards any public-looking name"),
    dict(id="DISP02", cat="dispatch", title="send value to a non-payable write",
         methods='''
    @gl.public.write
    def run(self) -> int:
        self.n = u256(1)
        return int(gl.message.value)
''', call=dict(method="run", value=1), predict="diverge", expect=["outcome", "storage"],
         why="GenVM refuses value on non-payable methods; Direct does not check"),
    dict(id="DISP03", cat="dispatch", title="view method that writes storage, called as a read",
         methods='''
    @gl.public.view
    def peek(self) -> int:
        self.n = u256(self.n + 1)
        return int(self.n)
''', call=dict(method="peek", mode="read"), predict="diverge", expect=["storage"],
         why="a read never changes state in GenVM; Direct keeps the write"),
    dict(id="DISP04", cat="dispatch", title="call a @gl.private method",
         methods='''
    @gl.private
    def secret(self) -> str:
        self.log = "secret-ran"
        return "secret"
''', call=dict(method="secret"), predict="diverge", expect=["outcome", "storage"], why="as DISP01"),

    # ------------------------------------------------------------------ message emission
    dict(id="MSG01", cat="message-emission", title="emit_transfer more than the contract holds",
         methods='''
    @gl.public.write
    def run(self) -> str:
        gl.get_contract_at(Address("0x" + "de" * 20)).emit_transfer(value=u256(10 ** 18))
        self.log = "sent"
        return "sent"
''', call=dict(method="run"), predict="diverge", expect=["outcome", "storage"],
         why="GenVM checks the contract balance; Direct drops the message (low confidence on the GenVM side)"),
    dict(id="MSG02", cat="message-emission", title="emit a message inside a nondet block",
         methods='''
    @gl.public.write
    def run(self) -> str:
        def leader():
            gl.get_contract_at(Address("0x" + "de" * 20)).emit(on="finalized").ping(1)
            return "emitted"
        return gl.vm.run_nondet(leader, lambda _r: True)
''', call=dict(method="run", leader_only=True), predict="match",
         why="GenVM forbids messages from nondet blocks; genlayer-test has the same guard (wasi_mock.py, 'forbidden inside eq_principle/run_nondet')"),

    # ------------------------------------------------------------------ web: mock vs real fetch (leader-only on studionet)
    dict(id="NDW01", cat="mock-web", title="body of a pinned file",
         imports="import hashlib\n",
         methods='''
    @gl.public.write
    def run(self) -> str:
        def leader():
            r = gl.nondet.web.get(URL)
            return hashlib.sha256(r.body).hexdigest()
        return gl.vm.run_nondet(leader, lambda _r: True)
''', call=dict(method="run", leader_only=True), direct=dict(mock_web="LICENSE"), predict="match",
         why="mock body is the same bytes as the pinned file"),
    dict(id="NDW02", cat="mock-web", title="response headers present",
         methods='''
    @gl.public.write
    def run(self) -> bool:
        def leader():
            r = gl.nondet.web.get(URL)
            return len(r.headers) > 0
        return gl.vm.run_nondet(leader, lambda _r: True)
''', call=dict(method="run", leader_only=True), direct=dict(mock_web="LICENSE"), predict="diverge", expect=["value"],
         why="the flat mock format always yields empty headers"),
    dict(id="NDW03", cat="mock-web", title="render(mode=text) of the pinned file",
         imports="import hashlib\n",
         methods='''
    @gl.public.write
    def run(self) -> str:
        def leader():
            t = gl.nondet.web.render(URL, mode="text")
            return hashlib.sha256(t.encode("utf-8")).hexdigest()
        return gl.vm.run_nondet(leader, lambda _r: True)
''', call=dict(method="run", leader_only=True), direct=dict(mock_web="LICENSE"), predict="diverge", expect=["value"],
         why="Direct returns the mock body verbatim; a browser render normalises text (low confidence)"),
    dict(id="NDW04", cat="mock-web", title="web.get outside any nondet block",
         methods='''
    @gl.public.write
    def run(self) -> int:
        r = gl.nondet.web.get(URL)
        return r.status
''', call=dict(method="run", leader_only=True), direct=dict(mock_web="LICENSE"), predict="diverge", expect=["outcome"],
         why="GenVM forbids nondet calls in deterministic mode; Direct serves the mock anywhere"),
    dict(id="NDW05", cat="mock-web", title="unmocked fetch in Direct",
         methods='''
    @gl.public.write
    def run(self) -> int:
        def leader():
            return gl.nondet.web.get(URL).status
        return gl.vm.run_nondet(leader, lambda _r: True)
''', call=dict(method="run", leader_only=True), predict="diverge", expect=["outcome"],
         why="Direct has no network and raises when no mock matches (documented)"),

    # ------------------------------------------------------------------ LLM: mock vs real call (leader-only)
    dict(id="NDL01", cat="mock-llm", title="type of a numeric-looking reply",
         methods='''
    @gl.public.write
    def run(self) -> str:
        def leader():
            return type(gl.nondet.exec_prompt("Reply with exactly the number 100 and nothing else.")).__name__
        return gl.vm.run_nondet(leader, lambda _r: True)
''', call=dict(method="run", leader_only=True), direct=dict(mock_llm=[[".*", "100"]]), predict="diverge",
         expect=["value"], why="Direct json-parses every mocked reply, so '100' becomes int; GenVM returns str"),
    dict(id="NDL02", cat="mock-llm", title="type of a JSON-looking reply without response_format",
         methods='''
    @gl.public.write
    def run(self) -> str:
        def leader():
            return type(gl.nondet.exec_prompt('Reply with exactly {"a": 1} and nothing else.')).__name__
        return gl.vm.run_nondet(leader, lambda _r: True)
''', call=dict(method="run", leader_only=True), direct=dict(mock_llm=[[".*", '{"a": 1}']]), predict="diverge",
         expect=["value"], why="as NDL01: dict in Direct, str in GenVM"),
    dict(id="NDL03", cat="mock-llm", title="exec_prompt outside any nondet block",
         methods='''
    @gl.public.write
    def run(self) -> str:
        return gl.nondet.exec_prompt("Reply with exactly the word hello and nothing else.")
''', call=dict(method="run", leader_only=True), direct=dict(mock_llm=[[".*", "hello"]]), predict="diverge",
         expect=["outcome"], why="as NDW04"),

    # ------------------------------------------------------------------ nondet semantics
    dict(id="NDV01", cat="nondet-semantics", title="validator that always disagrees",
         methods='''
    @gl.public.write
    def run(self) -> str:
        self.log = gl.vm.run_nondet(lambda: "x", lambda _r: False)
        return self.log
''', call=dict(method="run"), predict="diverge", expect=["outcome", "storage"],
         why="validators never run in Direct (documented: no multi-validator consensus)"),
    dict(id="NDV02", cat="nondet-semantics", title="leader returns a float",
         methods='''
    @gl.public.write
    def run(self) -> str:
        return str(gl.vm.run_nondet(lambda: 0.25, lambda _r: True))
''', call=dict(method="run", leader_only=True), predict="diverge", expect=["outcome"],
         why="GenVM must calldata-encode the leader result; Direct passes the raw object"),
    dict(id="NDV03", cat="nondet-semantics", title="storage write inside the leader function",
         methods='''
    @gl.public.write
    def run(self) -> str:
        def leader():
            self.log = "from-leader"
            return "done"
        return gl.vm.run_nondet(leader, lambda _r: True)
''', call=dict(method="run", leader_only=True), predict="diverge", expect=["outcome", "storage"],
         why="storage is read-only inside nondet blocks in GenVM"),
    dict(id="NDV04", cat="nondet-semantics", title="strict_eq on a deterministic value",
         methods='''
    @gl.public.write
    def run(self) -> str:
        self.log = gl.eq_principle.strict_eq(lambda: "same")
        return self.log
''', call=dict(method="run"), predict="match", why="all validators agree"),

    # ------------------------------------------------------------------ host vs sandbox environment
    dict(id="SBX01", cat="sandbox-env", title="sys.platform",
         imports="import sys\n",
         methods='''
    @gl.public.write
    def run(self) -> str:
        return sys.platform
''', call=dict(method="run"), predict="diverge", expect=["value"], why="host linux vs wasm"),
    dict(id="SBX02", cat="sandbox-env", title="read a host file",
         methods='''
    @gl.public.write
    def run(self) -> int:
        with open("/etc/hostname") as f:
            return len(f.read()) * 0 + 1
''', call=dict(method="run"), predict="diverge", expect=["outcome"], why="GenVM has no host file system"),
    dict(id="SBX03", cat="sandbox-env", title="start a thread",
         imports="import threading\n",
         methods='''
    @gl.public.write
    def run(self) -> int:
        out = []
        t = threading.Thread(target=lambda: out.append(1))
        t.start()
        t.join()
        return len(out)
''', call=dict(method="run"), predict="diverge", expect=["outcome"], why="no threads in the wasm interpreter"),

    # ------------------------------------------------------------------ deploy phase
    dict(id="DEP01", cat="storage-types", title="float storage field",
         fields="    f: float\n",
         methods='', call=None, predict="match",
         why="same storage builder on both sides (deploy-phase outcome compared)"),
]

# Cases run twice on studionet (separate deployments) as the repeat control.
REPEAT_ON_STUDIONET = ["CTL01", "CTL03"]
