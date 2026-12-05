# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
import genlayer as gl


class Contract(gl.contract.Contract):
	def __init__(self):
		pass

	@gl.public.write
	def main(self) -> int:
		# negative control: 1 GiB, every byte written
		x = b'\x01' * (1 << 30)
		return len(x)
