class ArrayOperations(gl.Contract):
    # Simple arrays
    numbers: DynArray[u256]
    names: DynArray[str]
    addresses: DynArray[Address]
    
    # Nested arrays
    matrix: DynArray[DynArray[u256]]
    
    def __init__(self):
        pass
    
    @gl.public.write
    def add_number(self, num: int):
        self.numbers.append(num)
    
    @gl.public.write
    def add_name(self, name: str):
        self.names.append(name)
    
    @gl.public.write
    def add_address(self, addr: str):
        address = Address(addr)
        self.addresses.append(address)
    
    @gl.public.view
    def get_number_at(self, index: int) -> int:
        if index < len(self.numbers):
            return self.numbers[index]
        return u256(0)
    
    @gl.public.view
    def get_array_length(self) -> int:
        return u256(len(self.numbers))
    
    @gl.public.write
    def remove_last(self):
        if len(self.numbers) > 0:
            self.numbers.pop()
    
    # Matrix operations
    @gl.public.write
    def add_row(self, row: DynArray[int]):
        self.matrix.append(row)
    
    @gl.public.view
    def get_matrix_element(self, row: int, col: int) -> int:
        if row < len(self.matrix) and col < len(self.matrix[row]):
            return self.matrix[row][col]
        return u256(0)
