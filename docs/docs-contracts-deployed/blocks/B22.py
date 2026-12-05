class Contract(gl.Contract):
    balances: TreeMap[str, u32]

    @gl.public.write
    def update_balance(self, user: str, amount: u32):
        self.balances[user] = amount

    @gl.public.view
    def get_balance(self, user: str):
        return self.balances.get(user, u32(0))
