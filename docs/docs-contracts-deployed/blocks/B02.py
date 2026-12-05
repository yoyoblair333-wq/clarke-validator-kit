# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import typing


class FetchGitHubProfile(gl.Contract):
    github_profile: str

    def __init__(self):
        self.github_profile = ""

    @gl.public.write
    def fetch_github_profile(self, github_handle: str) -> typing.Any:
        github_profile_url = "https://github.com/"+github_handle

        def fetch_github_profile_page_content() -> str:
            response = gl.nondet.web.get(github_profile_url)
            return response.body.decode("utf-8")

        self.github_profile = gl.eq_principle.strict_eq(fetch_github_profile_page_content)
        
    @gl.public.view
    def show_github_profile(self) -> str:       
        return self.github_profile
