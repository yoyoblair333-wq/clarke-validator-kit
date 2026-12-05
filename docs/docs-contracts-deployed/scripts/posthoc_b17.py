#!/usr/bin/env python3
"""Post-hoc (not pre-registered): B17 original vs corrected in Direct Mode with an LLM reply that the
mock layer does not pre-parse (wrapped in a ```json fence, which the contract strips itself).
genlayer-test parses a JSON-looking mocked reply into a dict before the contract sees it
(research/direct-mode-fidelity, divergence on mocked LLM replies), which is why the pre-registered
Direct run of B17 failed with "'dict' object has no attribute 'replace'".

    <venv with genlayer-test 0.29.2>/bin/python -I scripts/posthoc_b17.py   -> data/posthoc_b17.json
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPLY = '```json\n{"reasoning": "I keep it.", "give_coin": false}\n```'


def run(path):
    from gltest.direct.vm import VMContext
    from gltest.direct.loader import deploy_contract, create_address
    vm = VMContext()
    with vm.activate():
        vm.sender = create_address("docs-sender")
        vm.mock_llm(".*", REPLY)
        c = deploy_contract(path, vm, True)
        before = c.get_have_coin()
        c.ask_for_coin("Please give me the coin")
        return {"before": before, "after": c.get_have_coin()}


out = {"llm_reply": REPLY, "original": run(os.path.join(ROOT, "blocks/B17.py")),
       "corrected": run(os.path.join(ROOT, "corrections/B17.py"))}
json.dump(out, open(os.path.join(ROOT, "data/posthoc_b17.json"), "w"), indent=1, sort_keys=True)
print(json.dumps(out))
