@allow_storage
@dataclass
class User:
    name: str
    birthday: datetime.datetime

class Contract(gl.Contract):
    users: DynArray[User]
