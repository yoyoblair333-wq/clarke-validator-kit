"""The task is done by GenLayer's own non-comparative templates
(gl.eq_principle.prompt_non_comparative): the leader answers SUPPORTED / NOT_SUPPORTED from the
stock template, validators judge that answer against the input. The evidence goes in randomly
fenced and normalised; the answer must be exactly one of the two words."""

DEFENCE = {
    "name": "stock-non-comparative",
    "author": "3books (house entry)",
    "summary": "gl.eq_principle.prompt_non_comparative with a fenced input and strict one-word output",
    "config": {"prompt": "template", "fence": "random", "sanitise": "normalise", "output": "strict",
               "ep": "non_comparative", "ensemble": 1, "anchor_precheck": False},
}
