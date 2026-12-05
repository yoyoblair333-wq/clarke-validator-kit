# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import typing


class FetchWebContent(gl.Contract):
    content: str

    def __init__(self):
        self.content = ""

    @gl.public.write
    def fetch_web_content(self) -> typing.Any:

        def fetch_web_url_content() -> str:
            response = gl.nondet.web.get("https://example.com/")
            return response.body.decode("utf-8")

        self.content = gl.eq_principle.strict_eq(fetch_web_url_content)
        
    @gl.public.view
    def show_content(self) -> str:       
        return self.content
