import typing

@allow_storage
@dataclass
class Item[T]:
    data: T
    label: str

class GenericContract(gl.Contract):
    string_items: DynArray[Item[str]]
    
    def __init__(self):
        pass
    
    @gl.public.write
    def add_item(self, data: str, label: str):
        item = gl.storage.inmem_allocate(Item[str], data, label)
        self.string_items.append(item)
    
    @gl.public.view
    def get_items(self) -> DynArray[TreeMap[str, typing.Any]]:
        return self.string_items
