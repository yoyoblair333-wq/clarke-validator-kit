# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
ControlProbe - the deterministic control for tools/schemafix. No model call, no web call.

run(raw) runs sf_repair on a fixed reply in deterministic contract code and stores the outcome.
Every validator computes the same thing, so a correct network shows 0 rotations and 0 disagree
votes on these transactions. It also shows that the vendored repairer gives on chain exactly the
result it gives offline (verify.py compares the two).
The block between the BEGIN/END markers is a verbatim copy of ../schemafix.py.
"""

from genlayer import *

# @@VENDOR@@

SCHEMA = {"order": ["accept", "reason"],
          "fields": {"accept": {"type": "bool"}, "reason": {"type": "str", "min": 5, "max": 1000}}}


class ControlProbe(gl.Contract):
    runs: u256
    last: str

    def __init__(self):
        self.runs = u256(0)
        self.last = ""

    @gl.public.view
    def get_last(self) -> str:
        return self.last

    @gl.public.write
    def run(self, raw: str) -> str:
        if len(raw) > 4000:
            raise gl.vm.UserError("too long")
        try:
            v, text, actions = sf_repair(raw, SCHEMA)
            out = {"ok": True, "text": text, "actions": actions, "identical": text == raw,
                   "problems": sf_check(v, SCHEMA)}
        except SfReject as e:
            out = {"ok": False, "reject": e.code}
        self.last = json.dumps(out, ensure_ascii=False, sort_keys=True)
        self.runs = u256(int(self.runs) + 1)
        return self.last
