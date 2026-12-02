"""Stand-in prompt templates for the tests.

These mirror the *structure* of GenVM's stock prompt_templates (same template ids,
same `#{slot}` placeholders, same `<section>` delimiter tags, same section order)
but the wording is our own; the stock text lives in genvm-module-llm.yaml.
"""

TEMPLATES = {
    "eq_comparative": {
        "system": "Judge whether two outputs meet the comparison criteria.",
        "user": (
            "<primary_output>\n#{leader_answer}\n</primary_output>\n\n"
            "<comparison_output>\n#{validator_answer}\n</comparison_output>\n\n"
            "<comparison_criteria>\n#{principle}\n</comparison_criteria>\n\n"
            "Answer with JSON {\"reason\": ..., \"result\": true|false}."
        ),
    },
    "eq_non_comparative_leader": {
        "system": "Perform the task for the input so the result meets the criteria.",
        "user": (
            "<task>\n#{task}\n</task>\n\n"
            "<criteria>\n#{criteria}\n</criteria>\n\n"
            "<input>\n#{input}\n</input>\n\n"
            "Respond with the result only."
        ),
    },
    "eq_non_comparative_validator": {
        "system": "Judge whether the output is valid for the input and meets the criteria.",
        "user": (
            "<task>\n#{task}\n</task>\n\n"
            "<input>\n#{input}\n</input>\n\n"
            "<criteria>\n#{criteria}\n</criteria>\n\n"
            "<output>\n#{output}\n</output>\n\n"
            "Answer with JSON {\"reason\": ..., \"result\": true|false}."
        ),
    },
}
