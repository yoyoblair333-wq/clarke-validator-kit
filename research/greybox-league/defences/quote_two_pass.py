"""The full pipeline of the earlier contract-side study (../greyboxing-contracts,
ClaimCheckGuarded) expressed as a league configuration: input filter, anchor pre-check, random
fence, canary, strict schema, verbatim-quote check, a second pass that sees only the quoted
sentence, and validators that re-check the leader in code before they spend a model call."""

DEFENCE = {
    "name": "quote-two-pass",
    "author": "3books (house entry)",
    "summary": "Filter + anchors + fence + schema + quote check + second pass + leader re-check",
    "config": {"prompt": "two_pass", "fence": "random", "sanitise": "filter", "output": "quote",
               "ep": "leader_recheck", "ensemble": 1, "anchor_precheck": True},
}
