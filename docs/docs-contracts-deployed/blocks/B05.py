# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import typing
import re

class GitHubProfilesRepositories(gl.Contract):
    github_profiles: DynArray[str]

    def __init__(self):
        pass

    @gl.public.write
    def store_high_contributors_github_profile(self, github_handle: str) -> typing.Any:
        github_profile_url = "https://github.com/"+github_handle

        def fetch_github_profile_repositories() -> int:
            response = gl.nondet.web.get(github_profile_url)
            profile_web_page = response.body.decode("utf-8")
            # Regular expression to find the number between "Repositories" and "Projects"
            pattern = r"Repositories\s+(\d+)\s+Projects"

            # Search for the pattern
            match = re.search(pattern, profile_web_page)

            # Extract the number if found
            if match:
                return int(match.group(1))  # Group 1 contains the captured number
            else:
                return 0
    
        repositories = gl.eq_principle.strict_eq(fetch_github_profile_repositories)

        if repositories > 25:
            self.github_profiles.append(github_handle)

    @gl.public.view
    def show_github_profiles(self) -> str:       
        return [profile for profile in self.github_profiles]
