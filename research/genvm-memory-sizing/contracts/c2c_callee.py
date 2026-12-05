# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
import genlayer as gl
from genlayer import u32


class Contract(gl.contract.Contract):
	value: u32

	def __init__(self):
		self.value = u32(41)

	@gl.public.view
	def get(self) -> int:
		return self.value + 1
