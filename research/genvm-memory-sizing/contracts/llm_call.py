# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
import genlayer as gl


class Contract(gl.contract.Contract):
	def __init__(self):
		pass

	@gl.public.write
	def main(self) -> str:
		def run() -> str:
			return gl.nondet.exec_prompt('Answer with the single word OK.').strip()

		return gl.eq_principle.strict_eq(run)
