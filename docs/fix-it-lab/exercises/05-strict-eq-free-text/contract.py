# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class ReviewDesk(gl.Contract):
    verdict: str

    def __init__(self):
        pass

    @gl.public.write
    def classify(self, review: str) -> None:
        def ask() -> str:
            return gl.nondet.exec_prompt(
                f"Describe the sentiment of this customer review: {review}"
            )

        self.verdict = gl.eq_principle.strict_eq(ask)

    @gl.public.view
    def get_verdict(self) -> str:
        return self.verdict
