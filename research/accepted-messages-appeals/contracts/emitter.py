# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
Emitter - the parent contract of the on='accepted' message study.

    act(sink, switch)   reads the parity of `switch`'s balance through the network's own
                        JSON-RPC inside a non-deterministic block (validators re-read it and
                        agree only if it is unchanged), then, deterministically:
                          seq += 1                                  (the message id base)
                          emit(on='accepted')  sink.deliver(seq, 0, "ping:<parity>")   always
                          emit(on='accepted')  sink.deliver(seq, 1, "approve")        only if odd
                          emit(on='finalized') sink.commit(seq, [[idx, payload], ...]) always
                        Flipping the switch's parity between the original round and an appeal
                        makes the appeal validators disagree, so the appeal succeeds and the
                        re-execution reads the other parity (outcome flipped). Leaving it
                        unchanged makes the appeal fail (outcome kept).

The parity probe is the one used by gas-simulator-scenarios (FeeLab.flag). Nothing here is
useful as an application; it exists only to produce accepted-message deliveries under appeals.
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


class Emitter(gl.Contract):
    seq: u256
    outcomes: TreeMap[str, str]

    def __init__(self):
        self.seq = u256(0)

    @gl.public.write
    def act(self, sink: str, switch: str) -> str:
        def leader() -> str:
            return _balance_parity(switch)

        def validator(res) -> bool:
            return isinstance(res, gl.vm.Return) and res.calldata == _balance_parity(switch)

        p = gl.vm.run_nondet_unsafe(leader, validator)
        s = int(self.seq) + 1
        self.seq = u256(s)
        self.outcomes[str(s)] = p
        target = gl.get_contract_at(Address(sink))
        items = [[0, "ping:" + p]]
        target.emit(on="accepted").deliver(s, 0, "ping:" + p)
        if p == "odd":
            items.append([1, "approve"])
            target.emit(on="accepted").deliver(s, 1, "approve")
        target.emit(on="finalized").commit(s, json.dumps(items))
        return str(s) + ":" + p

    @gl.public.view
    def dump(self) -> str:
        return json.dumps({"seq": int(self.seq), "outcomes": {k: v for k, v in self.outcomes.items()}},
                          sort_keys=True)
