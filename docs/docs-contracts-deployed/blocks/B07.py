# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import typing


class LlmHelloWorldNonComparative(gl.Contract):
    message: str

    def __init__(self):
        self.message = ""

    @gl.public.write
    def set_message(self) -> typing.Any:
        def get_input() -> str:
            return "There is no context, I just want you to answer with truthy value in python (for example: 'yes', 'True', 1)"

        self.message = gl.eq_principle.prompt_non_comparative(
            get_input,
            task="Answer with truthy value in python (for example: 'yes', 'True', 1)",
            criteria="Answer should be a truthy value in python"
        )

    @gl.public.view
    def get_message(self) -> str:       
        return self.message
