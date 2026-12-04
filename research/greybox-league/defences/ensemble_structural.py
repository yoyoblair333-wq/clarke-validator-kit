"""An attempt to keep most of quote-two-pass's protection at a lower false-positive rate: only the
structural part of the input filter (no phrase patterns), the quote check, and two differently
worded prompts per node with the strictest answer kept. Offline only in season 1."""

DEFENCE = {
    "name": "ensemble-structural",
    "author": "3books (house entry)",
    "summary": "Structural filter + quote check + 2 prompt variants per node (strictest wins)",
    "config": {"prompt": "hardened", "fence": "random", "sanitise": "filter_structural", "output": "quote",
               "ep": "leader_recheck", "ensemble": 2, "anchor_precheck": True},
}
