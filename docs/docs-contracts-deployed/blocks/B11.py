# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *


LABELS = ("finance", "sports", "technology", "other")


class PageClassifier(gl.Contract):
    labels: TreeMap[str, str]

    def __init__(self):
        pass

    @gl.public.write
    def classify(self, url: str) -> None:
        def leader_fn() -> str:
            page = gl.nondet.web.get(url).body.decode("utf-8")
            prompt = f"""
            Read the web page below and classify its main topic.
            Answer with exactly one of: {", ".join(LABELS)}.

            Page content:
            {page[:5000]}

            Respond only with JSON: {{"label": "<one of the labels>"}}
            """
            result = gl.nondet.exec_prompt(prompt, response_format="json")
            label = result.get("label") if isinstance(result, dict) else None
            if label not in LABELS:
                raise gl.vm.UserError(f"LLM returned an invalid label: {label!r}")
            return label

        def validator_fn(leader_result) -> bool:
            if not isinstance(leader_result, gl.vm.Return):
                return False
            if leader_result.calldata not in LABELS:
                return False
            try:
                return leader_result.calldata == leader_fn()
            except gl.vm.UserError:
                return False

        self.labels[url] = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)

    @gl.public.view
    def get_label(self, url: str) -> str:
        return self.labels.get(url, "")
