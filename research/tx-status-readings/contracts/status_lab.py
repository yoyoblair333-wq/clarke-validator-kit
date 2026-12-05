# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
StatusLab - drives a transaction into a chosen consensus outcome so that each transaction
status can be produced on demand and read by every client.

The three methods are copied unchanged from FeeLab (research/gas-simulator-scenarios/contracts/
fee_lab.py in this repository), where each produced its outcome on studionet:

    agree()          deterministic write; every validator agrees            -> ACCEPTED
    vote(0)          every validator disagrees with the leader              -> UNDETERMINED
    stall(role)      "leader": the leader spins until the execution deadline -> LEADER_TIMEOUT
                     "validators": the validators spin                       -> VALIDATORS_TIMEOUT

Nothing here is useful as an application.
"""

from genlayer import *


def _spin() -> int:
    # GenVM's clock does not advance inside the sandbox, so this is an unbounded loop:
    # the network's execution deadline is what stops it.
    n = 0
    while True:
        n += 1


class StatusLab(gl.Contract):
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

    @gl.public.view
    def get_counter(self) -> int:
        return int(self.counter)
