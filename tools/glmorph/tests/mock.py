"""A mock studionet: returns transactions in the shape genlayer-py's get_transaction returns
(lifecycle, result_name, consensus_data.leader_receipt, consensus_history), from a scripted
judge function. No network."""
import hashlib
import json


def seat(vote, readable, model="policy:prd-mock-model"):
    return {"vote": vote, "execution_result": "SUCCESS",
            "result": {"status": "return", "payload": {"readable": readable}},
            "node_config": {"address": "0x" + hashlib.sha256((vote + model + str(readable)).encode()).hexdigest()[:40],
                            "primary_model": {"model": model}},
            "execution_stats": {"llm": {"tokens": {"node-x/" + model: {"in": 10, "out": 2}}}},
            "processing_time": 1000}


def tx(h, value, votes=("agree", "agree", "agree", "agree"), outcome="accepted", rounds=1, to="0xC0FFEE"):
    readable = json.dumps(value)
    results = []
    for r in range(rounds):
        results.append({"consensus_round": "Accepted" if r == rounds - 1 else "Rotated",
                        "leader_result": [seat("agree", readable)],
                        "validator_results": [seat(v, readable) for v in votes]})
    return {"hash": h, "to_address": to, "result_name": "MAJORITY_AGREE" if outcome == "accepted" else "NO_MAJORITY",
            "lifecycle": {"state": "decided", "outcome": outcome},
            "data": {"contract_address": to, "calldata": {"readable": "{}"}},
            "consensus_data": {"leader_receipt": [{"result": {"status": "return", "payload": {"readable": readable}}}],
                               "votes": {"0x%d" % i: v for i, v in enumerate(votes)}},
            "consensus_history": {"consensus_results": results}}


class MockTransport:
    """judge(method, args) -> (value, votes, outcome, rounds). Hashes are deterministic per call."""
    def __init__(self, judge):
        self.judge, self.sent, self.txs, self.gets = judge, [], {}, 0

    def _h(self, payload):
        return "0x" + hashlib.sha256((json.dumps(payload) + str(len(self.sent))).encode()).hexdigest()

    def deploy(self, code, args):
        h = self._h(["deploy", len(code)])
        self.sent.append(("deploy", h))
        self.txs[h] = tx(h, None)
        return h

    def call(self, address, method, args):
        h = self._h([method, args])
        self.sent.append((method, h))
        value, votes, outcome, rounds = self.judge(method, args)
        self.txs[h] = tx(h, value, votes, outcome, rounds, to=address)
        return h

    def get(self, h):
        self.gets += 1
        return self.txs.get(h)
