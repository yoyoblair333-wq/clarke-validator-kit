import json
import os

from sunsetkit import configs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EX = os.path.join(ROOT, "examples")
RAW = os.path.join(ROOT, "..", "ai-monoculture", "data", "studionet_validators_raw.json")


def test_genvm_yaml():
    fmt, e = configs.read(os.path.join(EX, "genvm-module-llm.default.yaml"))
    assert fmt == "genvm-module-llm"
    assert [x.model_id for x in e] == ["gpt-4o", "meta-llama/llama-3.3-70b-instruct", "claude-haiku-4-5-20251001",
                                       "grok-3", "gemini-2.5-flash", "meta-llama/Llama-3.3-70B-Instruct"]
    assert {x.backend for x in e if not x.enabled} == {"openai", "atoma"}


def test_model_level_disable_and_greybox(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("backends:\n  a:\n    models:\n      m1: {enabled: false}\n      m2: {meta: {greybox: {text: 2}}}\n")
    _, e = configs.read(str(p))
    assert [(x.model_id, x.enabled, x.position) for x in e] == [("m1", False, ""), ("m2", True, "text-2")]


def test_chain_spec():
    fmt, e = configs.read(os.path.join(EX, "greybox-docs-default.chain.yaml"))
    assert fmt == "chain-spec"
    assert e[0].backend == "openrouter" and e[0].model_id == "deepseek/deepseek-v3.2" and e[0].position == "text-1"
    assert e[-1].position == "image-3"


def test_studio_validators_order():
    fmt, e = configs.read(RAW)
    assert fmt == "studio-validators"
    firsts = [x for x in e if x.position == "first"]
    assert len(firsts) == 20
    owners = {x.owner for x in e}
    assert len(owners) == 20


def test_router_weights_decide_order():
    pol = ["policy", ["or", ["family_eq", "a"], ["family_eq", "b"], ["family_eq", "c"]],
           ["add", ["scale", 1, ["gate", ["family_eq", "a"], ["lit", 1]]],
            ["scale", 100, ["gate", ["family_eq", "c"], ["lit", 1]]],
            ["scale", 10, ["gate", ["family_eq", "b"], ["lit", 1]]]]]
    assert configs.validator_chain({"config": {"policy_ir": pol}}) == ["c", "b", "a"]
    assert configs.validator_chain({"config": {"models": ["x", "y"]}}) == ["x", "y"]


def test_text_and_lists(tmp_path):
    p = tmp_path / "l.txt"
    p.write_text("# comment\ngpt-4o  # inline\n\nclaude-sonnet-5.5\n")
    assert [x.model_id for x in configs.read(str(p))[1]] == ["gpt-4o", "claude-sonnet-5.5"]
    p.write_text("- a\n- b\n")
    assert [x.model_id for x in configs.read(str(p))[1]] == ["a", "b"]
    p.write_text(json.dumps(["a", "b"]))
    assert [x.model_id for x in configs.read(str(p))[1]] == ["a", "b"]
    p.write_text("gpt-4o\n")
    assert [x.model_id for x in configs.read(str(p))[1]] == ["gpt-4o"]
