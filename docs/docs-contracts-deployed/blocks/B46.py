import typing

@allow_storage
@dataclass
class UserData:
    name: str
    balance: u256
 
class SimpleContract(gl.Contract):
    users: TreeMap[Address, UserData]
    
    def __init__(self):
        pass
    
    @gl.public.write
    def create_user(self, name: str, balance: int):
        self.users[gl.message.sender_address] = UserData(name, balance)

    @gl.public.view
    def get_user(self, user_address: str) -> TreeMap[str, typing.Any]:
        address = Address(user_address)
        return self.users.get(address, UserData("", u256(0)))
