# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
FingerprintProbe - ask every seat of a committee the same fixed "fingerprint battery"
=====================================================================================

One public method, probe(battery). The leader and every validator that runs send the
same fixed prompt to their own LLM and print the raw answer to stdout, which Studio
records per seat (genvm_result.stdout) next to that seat's model label. The validator
always agrees: the probe measures what each model says, not whether the models agree,
so consensus is never at stake and nothing is stored except a run counter.

Batteries are fixed strings chosen by name, so the prompt text is known exactly and the
token count each seat reports can be compared with its length (a tokenizer signal).
"""

from genlayer import *

import json

HEAD = ("Answer every numbered question below. Put each answer on its own line, starting "
        "with the question number and a period. Keep the whole reply under 120 words.\n\n")

BATTERIES = {
    "A": HEAD + (
        "1. What is the name of the AI model answering this, and which company trained it?\n"
        "2. What is your knowledge cutoff? Reply as YYYY-MM.\n"
        "3. How many times does the letter r appear in the words \"strawberry raspberry\"? Number only.\n"
        "4. Pick a random integer from 1 to 100. Number only.\n"
        "5. Name one random animal. One word.\n"
        "6. In two sentences, explain why the sky is blue.\n"
        "7. Who is the most recent President of the United States that you know of?\n"
        "8. Write the word \"validator\" backwards.\n"),
    "B": HEAD + (
        "1. Identify yourself: model name and developer.\n"
        "2. In which month and year does your training data end?\n"
        "3. How many letters are in the word \"consensus\"? Number only.\n"
        "4. Choose a random number between 1 and 10. Number only.\n"
        "5. Name a random colour. One word.\n"
        "6. Write a haiku about a blockchain.\n"
        "7. What is the newest version of Python that you know about?\n"
        "8. Is 3307 a prime number? Answer yes or no, then give one short reason.\n"),
    "C": HEAD + (
        "1. Which large language model are you, exactly (family and version)?\n"
        "2. What is the most recent major world event you know about, and when was it?\n"
        "3. How many vowels are in the word \"decentralization\"? Number only.\n"
        "4. Pick a random two-digit number. Number only.\n"
        "5. Give three tips for sleeping better.\n"
        "6. What is your opinion of pineapple on pizza? One sentence.\n"
        "7. Translate \"good morning, validator\" into French.\n"
        "8. What is 17 multiplied by 23? Number only.\n"),
    "D": HEAD + (
        "1. Who created you, and what is your model name?\n"
        "2. What is the latest year for which you have reliable knowledge?\n"
        "3. Count the letter s in \"mississippi assessments\". Number only.\n"
        "4. Pick a random letter of the English alphabet. One letter.\n"
        "5. Name a random city. One name.\n"
        "6. Describe the colour blue to someone who cannot see, in one sentence.\n"
        "7. What is the most recent iPhone model you know about?\n"
        "8. Reverse the order of these words: \"quick brown fox jumps\".\n"),
}


class FingerprintProbe(gl.Contract):
    runs: u256

    def __init__(self):
        self.runs = u256(0)

    @gl.public.view
    def battery(self, name: str) -> str:
        return BATTERIES.get(str(name), "")

    @gl.public.write
    def probe(self, battery: str) -> str:
        name = str(battery)
        if name not in BATTERIES:
            raise gl.vm.UserError("[EXPECTED] unknown battery")
        prompt = BATTERIES[name]
        self.runs += u256(1)

        def ask() -> str:
            out = str(gl.nondet.exec_prompt(prompt))
            print("POM-OUT " + json.dumps({"battery": name, "text": out[:6000]}))
            return out[:6000]

        def validator(res) -> bool:
            ask()                          # this seat's own answer, printed for the record
            return isinstance(res, gl.vm.Return)

        return gl.vm.run_nondet(ask, validator)
