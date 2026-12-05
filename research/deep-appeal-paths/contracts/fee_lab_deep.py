# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FeeLab (deep appeal paths): every method of research/gas-simulator-scenarios/contracts/fee_lab.py,
plus one lever, jury(a, b), that reaches the replay-origin jury route
(Undetermined -> leader appeal -> replay ends in a validators timeout -> validator jury appeal).

    agree()                    deterministic write: every validator re-executes and agrees
    vote(agree_pct)            non-deterministic block: each validator agrees with probability
                               agree_pct/100 (os.urandom inside the validator function).
                               0 forces a unanimous disagreement, 100 a unanimous agreement.
    flag(addr)                 the leader reads the parity of addr's balance from the network's
                               own JSON-RPC; validators re-read it and agree only if it is
                               unchanged. Flipping the balance between the original round and an
                               appeal round makes the appeal validators disagree (outcome flip).
    gate(addr)                 validators agree only while addr's balance is odd, whatever the
                               leader returned: even forces a unanimous disagreement, and flipping
                               it to odd before an appeal lets the appeal round accept.
    stall(role)                spins inside the non-deterministic block until the network's
                               execution deadline kills it: role "leader" stalls only the leader,
                               "validators" only the validators. Forces a timeout.
    stall_if(addr)             the leader stalls only while addr's balance is even, so a
                               leader-timeout round can be appealed into a successful replay.
    jury(a, b)                 three phases read from two balance parities. While a is even every
                               validator disagrees (round 0 ends Undetermined). Once a is odd and
                               while b is even every validator spins (the leader-appeal replay ends in
                               a validators timeout). Once both are odd every validator agrees (the
                               validator jury overturns the timeout). Keeping b even through the jury
                               makes the jury time out too (it confirms the timeout).
    split()                    each validator (the leader's own check included) agrees, disagrees
                               or stalls with probability 1/3 each, so some rounds end with no
                               majority (for example 2 agree, 1 disagree, 2 timeouts).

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


def _spin() -> int:
    # GenVM's clock does not advance inside the sandbox (a time-based wait never ends), so this
    # is simply an unbounded loop: the network's execution deadline is what stops it.
    n = 0
    while True:
        n += 1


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
    def gate(self, addr: str) -> str:
        def leader() -> str:
            return _balance_parity(addr)

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return) and _balance_parity(addr) == "odd"

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "gate:" + v
        return v

    @gl.public.write
    def stall(self, role: str) -> str:
        def leader() -> str:
            if role == "leader":
                _spin()
            return "done"

        def validator(res) -> bool:
            if role == "validators":
                _spin()
            return isinstance(res, gl.vm.Return)

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "stall:" + role
        return v

    @gl.public.write
    def stall_if(self, addr: str) -> str:
        def leader() -> str:
            if _balance_parity(addr) == "even":
                _spin()
            return "done"

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return)

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "stall_if:" + v
        return v

    @gl.public.write
    def split(self) -> str:
        def leader() -> str:
            import os
            return os.urandom(4).hex()

        def validator(res) -> bool:
            import os
            k = os.urandom(1)[0] % 3
            if k == 2:
                _spin()
            return isinstance(res, gl.vm.Return) and k == 0

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "split:" + v
        return v

    @gl.public.write
    def jury(self, a: str, b: str) -> str:
        def leader() -> str:
            return "done"

        def validator(res) -> bool:
            if not isinstance(res, gl.vm.Return):
                return False
            if _balance_parity(a) != "odd":
                return False
            if _balance_parity(b) != "odd":
                _spin()
            return True

        v = gl.vm.run_nondet_unsafe(leader, validator)
        self.last = "jury:" + v
        return v

    @gl.public.view
    def state(self) -> dict:
        return {"counter": int(self.counter), "last": self.last}
