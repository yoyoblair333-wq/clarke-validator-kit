# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
import genlayer as gl


class Contract(gl.contract.Contract):
	def __init__(self):
		pass

	@gl.public.write
	def main(self, url: str) -> int:
		def run() -> int:
			return len(gl.nondet.web.render(url, mode='text'))

		return gl.eq_principle.strict_eq(run)
