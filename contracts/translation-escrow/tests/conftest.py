"""Direct Mode fixtures for TranslationEscrow (genlayer-test 0.29.2, GenVM v0.2.16 runner).

`te` deploys the contract and gives each test:
  * the parties (funder, translator, outsider) and a clock (`te.at(iso)`),
  * `te.serve(url, text)` to put a file behind a URL (a Direct Mode web mock),
  * `te.payments`, every transfer message the contract emitted, as (to, value),
  * `te.model_calls`, how many prompts reached the (mocked) model.
"""
import hashlib
import os
import re
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)  # lets test files import the helpers below
ROOT = os.path.dirname(HERE)
CONTRACT = os.path.join(ROOT, "contract", "translation_escrow.py")
DATA = os.path.join(ROOT, "data")

# The contract pins runner py-genlayer:1jb45aa8..., which ships in the GenVM v0.2.16 release.
# genlayer-test picks the newest release in ~/.cache/gltest-direct/, which may be a later one
# without this runner, so the tests always ask for v0.2.16.
GENVM_RELEASE = "v0.2.16"
try:
    from gltest.direct import sdk_loader as _sdk_loader
    _sdk_loader.list_cached_versions = lambda: [GENVM_RELEASE]
except ImportError:  # pragma: no cover - verify.py reports a missing toolchain as SKIP
    pass

T0 = "2026-12-05T12:00:00Z"
DEADLINE = "2026-12-20T00:00:00Z"
SOURCE_URL = "https://raw.githubusercontent.com/example/docs/0000000000000000000000000000000000000000/direct-mode.en.md"
ESCROW = 1_000_000


def read(rel):
    with open(os.path.join(DATA, rel), encoding="utf-8") as fh:
        return fh.read()


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class TE:
    def __init__(self, vm, deploy, alice, bob, charlie):
        self.vm = vm
        self.funder, self.translator, self.outsider = alice, bob, charlie
        self.payments = []
        self.model_calls = 0
        self._orig_llm = vm._match_llm_mock
        vm._match_llm_mock = self._count_llm
        vm._gl_call_hook = self._hook
        self.at(T0)
        vm.sender = alice
        self.c = deploy(CONTRACT, sdk_version=GENVM_RELEASE)
        self.at(T0)
        self.m = contract_module()

    def _count_llm(self, prompt):
        self.model_calls += 1
        return self._orig_llm(prompt)

    def _hook(self, vm, request):
        if "EthSend" in request:
            m = request["EthSend"]
            self.payments.append((bytes(m["address"].as_bytes), int(m["value"])))
            return {"ok": None}
        return None

    def at(self, ts):
        # genlayer-test 0.29 Direct Mode: warp() does not refresh gl.message_raw["datetime"]
        self.vm.warp(ts)
        if "genlayer.gl" in sys.modules:
            sys.modules["genlayer.gl"].message_raw["datetime"] = ts

    def as_(self, who, value=0):
        self.vm.sender = who
        self.vm.value = value

    def serve(self, url, text, status=200):
        body = text.encode("utf-8") if isinstance(text, str) else text
        pattern = "^" + re.escape(url) + "$"
        self.vm._web_mocks[:] = [m for m in self.vm._web_mocks if m[0].pattern != pattern]  # newest wins
        self.vm.mock_web(pattern, {"method": "GET", "response": {
            "status": status, "headers": {}, "body": body}})

    def create(self, source=None, k=7, partial_bps=7500, salt="s3cret", lang="es", reveal_hours=48,
               deadline=DEADLINE, value=ESCROW):
        source = read("source/direct-mode.en.md") if source is None else source
        self.serve(SOURCE_URL, source)
        self.as_(self.funder, value)
        jid = self.c.create_job(SOURCE_URL, sha(source), lang, deadline, k, partial_bps,
                                sha(salt) if salt else "", reveal_hours)
        self.vm.value = 0
        return jid

    def submit(self, jid, text, name="t.md"):
        url = f"https://raw.githubusercontent.com/example/docs/1111111111111111111111111111111111111111/{name}"
        self.serve(url, text)
        self.as_(self.translator)
        return self.c.submit(jid, url, sha(text))

    def judge(self, translation, bad=None, wrong=None):
        """Mock the model for stage two.

        bad:   {passage index: "R1".."R6"} the leader's model calls not kept (others: kept).
        wrong: set of passage indices where the validator's model says the verdict is wrong."""
        bad, wrong = bad or {}, wrong or set()
        for i, p in enumerate(self.m.passages_of(translation)):
            snippet = re.escape(p[:48])
            rule = bad.get(i, "NONE")
            leader = ('{"kept": true, "rule": "NONE", "evidence": ""}' if rule == "NONE" else
                      '{"kept": false, "rule": "%s", "evidence": "planted difference"}' % rule)
            self.vm.mock_llm(r"(?s)^You check one passage.*<<<TRANSLATION \w+>>>\n" + snippet, leader)
            self.vm.mock_llm(r"(?s)^You review another reviewer's verdict.*<<<TRANSLATION \w+>>>\n" + snippet,
                             '{"verdict_correct": %s}' % ("false" if i in wrong else "true"))

    def evaluate(self, jid, salt="s3cret", who=None):
        self.as_(who or self.funder)
        self.vm.clear_validators()
        return self.c.evaluate(jid, salt)

    def validators_agree(self):
        """Replay every captured validator of the last evaluate; list of booleans."""
        n = len(self.vm._captured_validators)
        return [self.vm.run_validator(index=i) for i in range(n)]


def contract_module():
    """The deployed contract's module, to call its pure helpers with the same code the contract runs."""
    return sys.modules["_contract_translation_escrow"]


def te_payments_to(te, who):
    return sum(v for a, v in te.payments if a == bytes(who))


@pytest.fixture
def te(direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie):
    return TE(direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie)
