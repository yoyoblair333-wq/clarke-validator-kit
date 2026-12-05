#!/usr/bin/env python3
"""Generate ci/docs-contracts.json (the CI script's per-block settings) from prereg/cases.json.

    python3 -I scripts/make_ci_config.py

Constructor arguments and Direct Mode mocks come from the frozen plan. Calls are added only where a
deterministic Direct Mode call shows a measured defect (B17, B23, B38, B41), so the CI fails on the
original block and passes on the corrected one.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEAD = "0x000000000000000000000000000000000000dEaD"
FENCED = '```json\n{"reasoning": "I keep it.", "give_coin": false}\n```'  # not pre-parsed by the mock layer
CALLS = {
    "B17": {"mock_llm": [[".*", FENCED]], "calls": [["ask_for_coin", ["Please give me the coin"], None],
                                                    ["get_have_coin", [], True]]},
    "B23": {"calls": [["add_user", ["Ada"], None]]},
    "B38": {"calls": [["set_data", ["v"], None], ["get_data", [DEAD], ""]]},
    "B41": {"calls": [["get_my_balance", [], 0]]},
}


def sub(x):
    if x in ("$HELPER", "$DEAD", "$SENDER"):
        return DEAD
    return [sub(y) for y in x] if isinstance(x, list) else x


def main():
    C = json.load(open(os.path.join(ROOT, "prereg/cases.json")))
    blocks, seen = {}, {}
    for c in C["cases"]:
        seen[c["file"]] = seen.get(c["file"], 0) + 1
        key = f"{c['file']}#{seen[c['file']]}"
        spec = {}
        if c.get("ctor"):
            spec["ctor"] = sub(c["ctor"])
        if c.get("direct_web"):
            spec["mock_web"] = c["direct_web"]
        if c.get("direct_llm"):
            spec["mock_llm"] = c["direct_llm"]
        spec.update(CALLS.get(c["id"], {}))
        if spec:
            spec["_block"] = c["id"]
            blocks[key] = spec
    IC = "pages/developers/intelligent-contracts/"
    cfg = {"_comment": "Per-block settings for check_docs_contracts.py (key = page#n, the n-th contract block on the page). "
                       "E105 is ignored: genvm-lint 0.11.1-rc.2 reports it for any class named Contract, and such "
                       "contracts deploy on Studionet. The allowed fragment failures are lint rules that the docs "
                       "contradict and that were not tested on chain.",
           "ignore_lint_codes": ["E105"],
           "allow_fragment_failures": {
               IC + "features/special-methods.mdx#1": "E013/E019 on methods the page documents as public; untested on chain",
               IC + "features/value-transfers.mdx#2": "E106 __init__ absent (fragment); untested on chain",
               IC + "features/value-transfers.mdx#3": "E019 on __receive__ decorated @gl.public.write.payable; untested on chain",
               IC + "storage.mdx#2": "E106 __init__ absent (fragment); untested on chain",
               IC + "storage.mdx#3": "E106 __init__ absent (fragment); untested on chain"},
           "blocks": blocks}
    json.dump(cfg, open(os.path.join(ROOT, "ci/docs-contracts.json"), "w"), indent=1)
    print(len(blocks), "blocks configured")


if __name__ == "__main__":
    main()
