# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, patterns 01-08: state, mappings, arrays, structs, return values, constants."""
import dataclasses
from dataclasses import dataclass

from genlayer import *


# --8<-- [start:p06-struct]
@allow_storage
@dataclass
class Proposal:
    title: str
    votes: u256
# --8<-- [end:p06-struct]


class StorageBasics(gl.Contract):
    # --8<-- [start:p01-fields]
    count: u256
    owner: Address
    paused: bool
    label: str
    # --8<-- [end:p01-fields]
    balances: TreeMap[Address, u256]
    allowances: TreeMap[Address, TreeMap[Address, u256]]
    items: DynArray[u256]
    proposals: DynArray[Proposal]
    fee_bps: u256

    # --8<-- [start:p08-constant]
    MAX_FEE_BPS = 500  # no annotation: a class constant, not a storage field
    # --8<-- [end:p08-constant]

    def __init__(self):
        self.owner = gl.message.sender_address
        self.fee_bps = u256(30)

    # --8<-- [start:p01-getter]
    @gl.public.view
    def get_count(self) -> int:
        return self.count

    @gl.public.write
    def increment(self) -> None:
        self.count += 1
    # --8<-- [end:p01-getter]

    @gl.public.view
    def defaults(self) -> dict:
        return {"count": self.count, "paused": self.paused, "label": self.label}

    # --8<-- [start:p02-read]
    @gl.public.view
    def balance_of(self, who: Address) -> int:
        return self.balances.get(who, u256(0))

    @gl.public.view
    def balance_of_unchecked(self, who: Address) -> int:
        return self.balances[who]  # KeyError for an address never written
    # --8<-- [end:p02-read]

    # --8<-- [start:p03-iterate]
    @gl.public.write
    def credit(self, who: Address, amount: u256) -> None:
        self.balances[who] = self.balances.get(who, u256(0)) + amount

    @gl.public.write
    def close(self, who: Address) -> None:
        del self.balances[who]  # KeyError if `who` has no entry

    @gl.public.view
    def holders(self) -> list:
        return [who.as_hex for who in self.balances]  # sorted by key, not by insertion

    @gl.public.view
    def holder_count(self) -> int:
        return len(self.balances)
    # --8<-- [end:p03-iterate]

    # --8<-- [start:p04-nested]
    @gl.public.write
    def approve(self, spender: Address, amount: u256) -> None:
        mine = self.allowances.get_or_insert_default(gl.message.sender_address)
        mine[spender] = amount

    @gl.public.write
    def approve_naive(self, spender: Address, amount: u256) -> None:
        self.allowances[gl.message.sender_address][spender] = amount  # KeyError on a first approval

    @gl.public.view
    def allowance(self, owner: Address, spender: Address) -> int:
        inner = self.allowances.get(owner)
        return 0 if inner is None else inner.get(spender, u256(0))
    # --8<-- [end:p04-nested]

    # --8<-- [start:p05-array]
    @gl.public.write
    def push(self, value: u256) -> None:
        self.items.append(value)

    @gl.public.write
    def pop(self) -> None:
        self.items.pop()  # returns None, like Solidity; raises on an empty array

    @gl.public.view
    def last(self) -> int:
        return self.items[-1]  # negative indexes count from the end
    # --8<-- [end:p05-array]

    @gl.public.view
    def items_len(self) -> int:
        return len(self.items)

    # --8<-- [start:p06-ref]
    @gl.public.write
    def add_proposal(self, title: str) -> None:
        p = Proposal(title=title, votes=u256(0))
        self.proposals.append(p)  # copies p into storage
        p.votes = u256(99)        # changes the local copy only

    @gl.public.write
    def vote(self, i: u32) -> None:
        p = self.proposals[i]     # a reference into storage, like `Proposal storage p`
        p.votes += 1              # persists

    @gl.public.write
    def vote_on_copy(self, i: u32) -> None:
        p = dataclasses.replace(self.proposals[i])  # an explicit in-memory copy, like `memory`
        p.votes += 1                                # does not persist
    # --8<-- [end:p06-ref]

    @gl.public.view
    def votes_of(self, i: u32) -> int:
        return self.proposals[i].votes

    # --8<-- [start:p07-returns]
    @gl.public.view
    def summary_tuple(self) -> tuple:
        return (self.label, self.count)

    @gl.public.view
    def proposal_as_dict(self, i: u32) -> dict:
        p = self.proposals[i]
        return {"title": p.title, "votes": p.votes}
    # --8<-- [end:p07-returns]

    # --8<-- [start:p08-immutable]
    @gl.public.write
    def set_fee(self, fee_bps: u256) -> None:
        if fee_bps > self.MAX_FEE_BPS:
            raise gl.vm.UserError("fee too high")
        self.fee_bps = fee_bps

    @gl.public.write
    def set_undeclared(self, value: u256) -> None:
        self.MAX_FEE_BPS = value  # no error, but not a field: gone after this transaction

    @gl.public.view
    def max_fee(self) -> int:
        return self.MAX_FEE_BPS
    # --8<-- [end:p08-immutable]

    @gl.public.view
    def get_fee(self) -> int:
        return self.fee_bps
