class MapOperations(gl.Contract):
    # Simple maps
    balances: TreeMap[Address, u256]
    names: TreeMap[str, str]
    flags: TreeMap[str, bool]
    
    def __init__(self):
        pass
    
    @gl.public.write
    def set_balance(self, address: str, amount: int):
        account = Address(address)
        self.balances[account] = amount
    
    @gl.public.write
    def set_name(self, key: str, name: str):
        self.names[key] = name
    
    @gl.public.view
    def get_balance(self, address: str) -> int:
        account = Address(address)
        return self.balances.get(account, u256(0))
    
    @gl.public.view
    def get_name(self, key: str) -> str:
        return self.names.get(key, "")
    
    @gl.public.view
    def has_balance(self, address: str) -> bool:
        account = Address(address)
        return account in self.balances
