class Contract(gl.Contract):
    counter: u32
    name: str
    active: bool

    @gl.public.write
    def set_data(self, count: u32, new_name: str):
        self.counter = count
        self.name = new_name
