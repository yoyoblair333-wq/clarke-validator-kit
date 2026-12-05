# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


class Moderator(gl.Contract):
    allowed: bool
    checked: bool

    def __init__(self):
        pass

    @gl.public.write
    def check(self, post: str) -> None:
        def ask() -> bool:
            reply = gl.nondet.exec_prompt(
                'Is this post allowed on a family forum? Reply as JSON: {"allowed": true or false}\n'
                f"Post: {post}",
                response_format="json",
            )
            return bool(reply["allowed"])

        self.allowed = gl.eq_principle.strict_eq(ask)
        self.checked = True

    @gl.public.view
    def is_allowed(self) -> bool:
        return self.allowed
