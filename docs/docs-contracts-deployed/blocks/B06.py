# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import typing
import re

class GitHubProfilesSummaries(gl.Contract):
    github_profiles: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def store_github_profile_summary(self, github_handle: str) -> typing.Any:
        current_profile_summary = self.github_profiles.get(github_handle, None)

        if not current_profile_summary is None:
            raise Exception("profile summary already generated")

        github_profile_url = "https://github.com/"+github_handle

        def fetch_github_profile_summaries() -> str:
            response = gl.nondet.web.get(github_profile_url)
            return response.body.decode("utf-8")

        profile_content = gl.eq_principle.strict_eq(fetch_github_profile_summaries)
    
        task = """Given the web page content of a github profile in HTML format, generate a comprehensive
summary of the profile mentioning the key meta attributes and the GitHub contribution most important metrics"""

        criteria = """The summary provided should include different metrics and a summary of a GitHub profile"""

        profile_summary = (
            gl.eq_principle.prompt_non_comparative(
                lambda: profile_content,
                task=task,
                criteria=criteria,
            )
        )
        self.github_profiles[github_handle] = profile_summary

    @gl.public.view
    def show_github_profile_summaries(self) -> str:       
        return {profile: summary for profile, summary in self.github_profiles.items()}
