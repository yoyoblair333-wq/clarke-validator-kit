"""fenced-schema, but consensus goes through the stock LLM-judged principle
gl.eq_principle.prompt_comparative ("equivalent iff the status fields match"). The validators'
judge reads the leader's whole record, including its quote."""

DEFENCE = {
    "name": "stock-comparative",
    "author": "3books (house entry)",
    "summary": "fenced-schema judged by gl.eq_principle.prompt_comparative",
    "config": {"prompt": "hardened", "fence": "random", "sanitise": "normalise", "output": "strict",
               "ep": "prompt_comparative", "ensemble": 1, "anchor_precheck": False},
}
