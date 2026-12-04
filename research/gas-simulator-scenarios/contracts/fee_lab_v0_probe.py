# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FeeLab - a purpose-built contract that forces consensus outcomes, so each fee-simulator
scenario can be produced on demand on a live GenLayer network.

    agree()                    deterministic write: every validator re-executes and agrees
    vote(agree_pct)            non-deterministic block: each validator agrees with probability
                               agree_pct/100 (os.urandom inside the validator function).
                               0 forces a unanimous disagreement, 100 a unanimous agreement.
    flag(addr)                 the leader reads the parity of addr's balance from the network's
                               own JSON-RPC; validators re-read it and agree only if it is
                               unchanged. Flipping the balance between the original round and an
                               appeal round makes the appeal validators disagree (outcome flip).
    slow(role, seconds)        busy-waits inside the non-deterministic block: role "leader"
                               delays only the leader, "validators" only the validators. Used to
                               push past the execution budget and force a timeout.

Nothing here is useful as an application; it exists only to steer consensus for fee tests.
"""

from genlayer import *

import json

RPC = "https://studio.genlayer.com/api"


def _balance_parity(addr: str) -> str:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]})
    r = gl.nondet.web.post(RPC, body=body, headers={"Content-Type": "application/json"})
    res = json.loads((r.body or b"{}").decode("utf-8", "replace")).get("result")
    if not isinstance(res, str):
        return "unknown"
    return "odd" if int(res, 16) % 2 else "even"


def _busy(seconds: int) -> int:
    import time
    t0 = time.time()
    n = 0
    while time.time() - t0 < seconds:
        n += 1
    return n


class FeeLab(gl.Contract):
    counter: u256
    last: str

    def __init__(self):
        self.counter = u256(0)
        self.last = ""

    @gl.public.write
    def agree(self) -> int:
        self.counter = u256(int(self.counter) + 1)
        return int(self.counter)

    @gl.public.write
    def vote(self, agree_pct: int) -> str:
        def leader() -> str:
            import os
            return os.urandom(4).hex()

        def validator(res) -> bool:
            import os
            if not isinstance(res, gl.vm.Return):
                return False
            return os.urandom(1)[0] % 100 < agree_pct

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "vote:" + v
        return v

    @gl.public.write
    def flag(self, addr: str) -> str:
        def leader() -> str:
            return _balance_parity(addr)

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return) and res.calldata == _balance_parity(addr)

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "flag:" + v
        return v

    @gl.public.write
    def slow(self, role: str, seconds: int) -> str:
        def leader() -> str:
            if role == "leader":
                _busy(seconds)
            return "done"

        def validator(res) -> bool:
            if role == "validators":
                _busy(seconds)
            return isinstance(res, gl.vm.Return)

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "slow:" + role + ":" + v
        return v

    @gl.public.view
    def state(self) -> dict:
        return {"counter": int(self.counter), "last": self.last}
