from genlayer import *
from dataclasses import dataclass

import json
import typing

@allow_storage
@dataclass
class User:
    name: str
    age: u8
    balance: u256
 
class UserArrayOperations(gl.Contract):
    users: DynArray[User]
    user_ids: DynArray[str]
    
    def __init__(self):
        pass
    
    @gl.public.write
    def add_user(self, name: str, age: int, balance: int):
        user = User(name=name, age=age, balance=balance)
        self.users.append(user)
        self.user_ids.append(f"user_{len(self.users)}")
    
    @gl.public.view
    def find_user_by_name(self, name: str) -> TreeMap[str, typing.Any]:
        for user in self.users:
            if user.name == name:
                return user
        return User("", u8(0), u256(0))
