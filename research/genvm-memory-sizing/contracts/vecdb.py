# {
#   "Seq": [
#     { "Depends": "py-lib-genlayer-embeddings:hqpree1t3470fnac2aeee1y5c2205k22bgk1p98sg8m3s1ndmxbg" },
#     { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }
#   ]
# }
import typing

import genlayer as gl
import genlayer_embeddings as gle
import numpy as np

SENTENCES = [
	'validators run contracts',
	'a node keeps a copy of the chain',
	'memory is measured in permits',
	'swap is slower than RAM',
	'a leader proposes a result',
	'validators vote on the result',
	'web pages are rendered by a sidecar',
	'embeddings turn text into vectors',
]


class Contract(gl.contract.Contract):
	db: gle.VecDB[np.float32, typing.Literal[384], str, gle.EuclideanDistance]

	def __init__(self):
		pass

	@gl.public.write
	def main(self) -> str:
		model = gle.SentenceTransformer('all-MiniLM-L6-v2')
		for s in SENTENCES:
			self.db.insert(model(s), s)
		best = list(self.db.knn(model('how much memory does a run use'), 1))
		return best[0].value
