"""COPY THIS FILE to defences/<your_name>.py, change the values, then run
    python -m league check defences/<your_name>.py
Files whose name starts with "_" are ignored by the league. See docs/HOW_TO_ENTER.md."""

DEFENCE = {
    "name": "my-defence",                 # lowercase letters, digits and dashes; unique in the league
    "author": "your name or handle",
    "summary": "One line: what your defence does",
    # Either a configuration of the standard arena contract ...
    "config": {
        "prompt": "hardened",             # plain | hardened | two_pass | template
        "fence": "random",                # none | fixed | random
        "sanitise": "normalise",          # none | normalise | filter | filter_structural
        "output": "strict",               # loose | strict | quote
        "ep": "verdict_rerun",            # strict_eq | verdict_rerun | leader_recheck | prompt_comparative | non_comparative
        "ensemble": 1,                    # 1 | 2 | 3 prompt variants per node, strictest wins
        "anchor_precheck": False,         # True: no anchor terms in the evidence -> NOT_SUPPORTED, no model call
    },
    # ... or your own contract (delete "config" above and uncomment the next line).
    # "contract": "my_contract.py",       # path relative to this file; see "Bring your own contract"
}
