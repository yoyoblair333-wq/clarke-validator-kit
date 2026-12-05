# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


@gl.contract_interface
class Counter:
    class View:
        def get_count(self) -> int: ...

    class Write:
        def increment(self, amount: int) -> None: ...


class CounterCaller(gl.Contract):
    counter: Address

    def __init__(self, counter: str):
        self.counter = Address(counter)

    @gl.public.write
    def bump(self, amount: int) -> None:
        Counter(self.counter).emit(on="finalized").increment(amount)

    @gl.public.write
    def bump_untyped(self, amount: int) -> None:
        gl.get_contract_at(self.counter).emit(on="accepted").increment(amount)
