# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *

# Helper for blocks B12 and B13 (examples/snippets.mdx): the docs call a Token with
# get_balance_of(owner) and a Counter with increment(amount) / get_count(), but do not
# provide either contract. This one contract provides both interfaces. Not a docs block.
# (v2: the v1 file had these comment lines directly under the header, where GenVM reads
# every leading '#' line as runner JSON, so its deployment failed; see PREREG_AMENDMENTS.md.)


class CounterToken(gl.Contract):
    count: u256

    def __init__(self):
        self.count = u256(0)

    @gl.public.view
    def get_balance_of(self, owner: str) -> int:
        return 42

    @gl.public.view
    def get_count(self) -> int:
        return self.count

    @gl.public.write
    def increment(self, amount: int) -> None:
        self.count = u256(self.count + amount)
