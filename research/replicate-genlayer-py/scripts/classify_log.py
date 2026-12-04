"""Summarise a pytest -v log of the genlayer-py e2e suite: outcome and root-cause hint per test."""
import re, sys
text = open(sys.argv[1], errors="replace").read()
head = text.split("= FAILURES =")[0] if "= FAILURES =" in text else text.split("slowest durations")[0]
outcome = dict(re.findall(r"^(tests/e2e/tests/\S+::\S+)[\s\S]*?\b(PASSED|FAILED|ERROR|SKIPPED)\b", head, re.M))
for line in re.findall(r"^(?:FAILED|PASSED) (tests/e2e/\S+)", text, re.M):
    pass
sections = re.split(r"\n_{5,} (test_\S+) _{5,}\n", text)
causes = {}
for i in range(1, len(sections), 2):
    name, body = sections[i], sections[i + 1]
    m = (re.search(r"'payload': '([^']*)'", body) or re.search(r'"payload": "([^"]*)"', body))
    rev = re.search(r"was reverted\. (\w+)", body)
    gerr = re.search(r"GenLayerError: ([^\n]{0,160})", body)
    aerr = re.search(r"^E\s+(assert [^\n]{0,120}|AssertionError[^\n]{0,120})", body, re.M)
    causes[name] = (f"revert {rev.group(1)}" if rev else
                    f"contract_error '{m.group(1)}'" if m else
                    f"GenLayerError {gerr.group(1)}" if gerr else
                    (aerr.group(1) if aerr else "?"))
for test, res in outcome.items():
    short = test.split("::")[1]
    key = next((k for k in causes if short.startswith(k.split("[")[0]) or k.startswith(short.split("[")[0])), None)
    print(f"{res:7} {short:60} {causes.get(key, '') if res != 'PASSED' else ''}")
