# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class ReviewDesk(gl.Contract):
    verdict: str

    def __init__(self):
        pass

    @gl.public.write
    def classify(self, review: str) -> None:
        def ask() -> str:
            reply = gl.nondet.exec_prompt(
                "Classify the sentiment of this customer review. Answer with exactly one word: "
                f"positive, negative or neutral.\nReview: {review}"
            )
            return reply.strip().strip(".!").lower()

        self.verdict = gl.eq_principle.strict_eq(ask)

    @gl.public.view
    def get_verdict(self) -> str:
        return self.verdict
