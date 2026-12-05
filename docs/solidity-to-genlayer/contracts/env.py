# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Solidity to GenLayer, patterns 10, 24, 25: events, time, randomness."""
import random
import time
from datetime import datetime, timezone

from genlayer import *


# --8<-- [start:p10-event]
class Transfer(gl.Event):
    def __init__(self, from_: Address, to: Address, /, **blob): ...  # indexed fields in A-Z order, then the rest


class TransferUnsorted(gl.Event):
    def __init__(self, to: Address, from_: Address, /, **blob): ...  # same fields, other order
# --8<-- [end:p10-event]


class Env(gl.Contract):
    sends: u256
    stamped_iso: str
    stamped_unix: u64
    stamped_time: u64
    roll_in_tx: u64

    def __init__(self):
        pass

    # --8<-- [start:p10-emit]
    @gl.public.write
    def send(self, to: Address, amount: u256) -> None:
        self.sends += 1
        Transfer(gl.message.sender_address, to, amount=amount).emit()
    # --8<-- [end:p10-emit]

    # --8<-- [start:p10-binding]
    @gl.public.view
    def event_fields(self, to: Address, from_: Address) -> dict:
        ev = TransferUnsorted(to, from_, amount=u256(5))  # positional, in declared order
        return {"signature": ev.signature, "to": ev._blob["to"].as_hex, "from_": ev._blob["from_"].as_hex}
    # --8<-- [end:p10-binding]

    @gl.public.view
    def get_sends(self) -> int:
        return self.sends

    # --8<-- [start:p24-time]
    @gl.public.write
    def stamp(self) -> None:
        self.stamped_iso = gl.message_raw["datetime"]                    # ISO 8601 string
        self.stamped_unix = int(datetime.now(timezone.utc).timestamp())  # like block.timestamp
        self.stamped_time = int(time.time())
        self.roll_in_tx = random.getrandbits(64)

    @gl.public.view
    def message_fields(self) -> list:
        return sorted(gl.message_raw.keys())  # no block number among them
    # --8<-- [end:p24-time]

    @gl.public.view
    def stamps(self) -> dict:
        return {"iso": self.stamped_iso, "unix": self.stamped_unix, "time": self.stamped_time,
                "roll_in_tx": self.roll_in_tx}

    # --8<-- [start:p25-random]
    @gl.public.view
    def roll(self) -> int:
        return random.getrandbits(64)  # the same number on every call

    @gl.public.view
    def roll_seeded(self, salt: str) -> int:
        seed = Keccak256((gl.message_raw["datetime"] + salt).encode()).digest()
        return random.Random(seed).getrandbits(64)  # varies with the transaction time and the salt
    # --8<-- [end:p25-random]
