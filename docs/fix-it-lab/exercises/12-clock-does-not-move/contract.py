# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *

from datetime import datetime, timezone


class Faucet(gl.Contract):
    cooldown_s: u32
    last_claim: TreeMap[Address, u64]

    def __init__(self, cooldown_s: int):
        self.cooldown_s = u32(cooldown_s)

    @gl.public.write
    def claim(self) -> None:
        now = int(datetime.now(timezone.utc).timestamp())
        who = gl.message.sender_address
        last = self.last_claim.get(who, None)
        if last is not None and now < last + self.cooldown_s:
            raise gl.vm.UserError("too soon, wait for the cooldown")
        self.last_claim[who] = u64(now)
