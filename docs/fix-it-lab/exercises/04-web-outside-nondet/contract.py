# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *

import json

PRICE_URL = "https://prices.example.test/gen.json"


class PriceFeed(gl.Contract):
    price_cents: u32

    def __init__(self):
        pass

    @gl.public.write
    def refresh(self) -> None:
        page = gl.nondet.web.get(PRICE_URL)
        self.price_cents = u32(json.loads(page.body.decode())["cents"])

    @gl.public.view
    def price(self) -> int:
        return self.price_cents
