"""A local stand-in for the part of genlayer-py that prices and sends a write (exercise 11).

It keeps the two estimator names of genlayer-py, and copies one behaviour observed on studionet:
a write that emits more messages than its fees allocate a message budget for is CANCELED,
even though the contract code itself ran fine (kit docs/docs-contracts-deployed, snippets B10
and B13, txs 0xbd1591198d54abc83e52e129a70d379c01301e4873d27735852b8848be2f01e3 and
0x22a31ee026884b1fa5c47b3636aa619f80a64b3a3490d9d9266dd4edaf088fb3; its data/fee_probe.json
shows 0 message allocations in the plain estimate and 1 in the write estimate).

The amounts below are the ones studionet's estimators returned in that fee probe; only the
number of message allocations matters to the lab.
"""
from . import genvm_rules

PLAIN_FEE_VALUE = 377414400010352          # fee_probe.json, a write with no message (B14)
MESSAGE_BUDGET = 120000000000010352        # fee_probe.json, budget of one message allocation


class _Capture:
    def __init__(self, vm):
        self.vm = vm
        self.messages = []

    def __enter__(self):
        self.prev = getattr(self.vm, "_gl_call_hook", None)

        def hook(vm, request):
            if isinstance(request, dict) and "PostMessage" in request:
                self.messages.append(request["PostMessage"])
                return {"ok": None}
            return None

        self.vm._gl_call_hook = hook
        return self

    def __exit__(self, *exc):
        self.vm._gl_call_hook = self.prev


class LabClient:
    """`client` in exercise 11. The contract being called is registered with `add(address, contract)`.

    Direct Mode runs one contract per test, so the recipient of a message is not run; the
    client records each delivered message in `delivered` instead.
    """

    def __init__(self, vm):
        self.vm = vm
        self.contracts = {}
        self.delivered = []  # (recipient hex, method) of every message the network delivered

    def add(self, address, contract):
        self.contracts[bytes(address.as_bytes)] = contract

    def _run(self, address, function_name, args):
        c = self.contracts[bytes(address.as_bytes)]
        with _Capture(self.vm) as cap:
            genvm_rules.call(self.vm, c, function_name, *args)
        return cap.messages

    # --- the two estimators (genlayer-py names) ---------------------------------------
    def estimate_transaction_fees(self):
        """Plain estimate: does not run the call, so it cannot know about messages."""
        return {"feeValue": PLAIN_FEE_VALUE, "message_allocations": []}

    def estimate_transaction_fees_for_write(self, address, function_name, args):
        """Runs the write once (a simulation, storage restored) and allocates one budget per message."""
        snap = self.vm._storage.snapshot()
        try:
            msgs = self._run(address, function_name, args)
        finally:
            self.vm._storage.restore(snap)
        return {"feeValue": PLAIN_FEE_VALUE + MESSAGE_BUDGET * len(msgs),
                "message_allocations": [{"budget": MESSAGE_BUDGET, "recipient": m["address"]} for m in msgs]}

    # --- sending -----------------------------------------------------------------------
    def write_contract(self, address, function_name, args, fees):
        snap = self.vm._storage.snapshot()
        msgs = self._run(address, function_name, args)
        allocated = len(fees.get("message_allocations", []))
        if genvm_rules.RULES_ON and len(msgs) > allocated:
            self.vm._storage.restore(snap)
            return {"status": "CANCELED", "reason": f"{len(msgs)} message(s) emitted, "
                                                    f"{allocated} message fee budget(s) allocated"}
        for m in msgs:  # the network delivers each message after acceptance
            self.delivered.append((m["address"].as_hex, m["calldata"].get("method")))
        return {"status": "ACCEPTED", "messages": len(msgs)}
