   # { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
   from genlayer import *

   class MyContract(gl.Contract):
       # State variables with type annotations
       variable: str

       def __init__(self):
           self.variable = "initial value"

       @gl.public.view
       def read_method(self) -> str:
           return self.variable

       @gl.public.write
       def write_method(self, new_value: str):
           self.variable = new_value
