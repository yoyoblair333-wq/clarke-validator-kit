# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
import genlayer as gl
from genlayer import u32


class Contract(gl.contract.Contract):
	m: gl.storage.TreeMap[u32, str]

	def __init__(self):
		pass

	@gl.public.write
	def main(self) -> int:
		# 2,000 entries of 200 characters each
		for i in range(2000):
			self.m[u32(i)] = str(i).rjust(200, 'x')
		return len(self.m)
