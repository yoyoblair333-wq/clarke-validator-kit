"""Fallback chains: parsing studionet's router policies and the GenVM default rules."""
import json

from monoculture.chains import (Candidate, _policy_order, default_rc7_chain, family_of,
                                greybox_release_text_chain, load_studionet)
from conftest import ROOT

DATA = ROOT / "data"
ALL4 = {"HEURISTKEY", "ANTHROPICKEY", "XAIKEY", "GEMINIKEY"}


def test_family_of_strips_vendor_and_policy_prefix():
    assert family_of("openai/gpt-6.1-sol") == "gpt-6.1-sol"
    assert family_of("policy:prd-glm-5.3") == "glm-5.3"
    assert family_of("meta-llama/llama-3.3-70b-instruct") == "llama-3.3-70b-instruct"


def test_policy_order_follows_gate_weights_not_listing_order():
    ir = ["policy", ["or", ["family_eq", "c"], ["family_eq", "a"], ["family_eq", "b"]],
          ["add", ["scale", 1, ["gate", ["family_eq", "c"], ["lit", 1]]],
           ["scale", 100, ["gate", ["family_eq", "a"], ["lit", 1]]],
           ["scale", 10, ["gate", ["family_eq", "b"], ["lit", 1]]],
           ["scale", 0.45, ["neg", ["normalize", ["field", "price_out"]]]]]]
    assert _policy_order(ir) == ["a", "b", "c"]


def test_studionet_registry_shape():
    reg = load_studionet(DATA / "studionet_validators_raw.json")
    assert len(reg) == 20
    gws = [v["gateway"] for v in reg.values()]
    assert gws.count("llm-router") == 16 and gws.count("openrouter") == 4
    # every chain has three candidates and every one contains gpt-6.1-sol
    assert all(len(v["chain"]) == 3 for v in reg.values())
    assert all(any(c.family == "gpt-6.1-sol" for c in v["chain"]) for v in reg.values())
    # first family of each chain equals the validator's own label
    for v in reg.values():
        assert v["chain"][0].family == family_of(v["label"])


def test_raw_registry_holds_no_secret_values():
    raw = json.loads((DATA / "studionet_validators_raw.json").read_text())
    for v in raw["result"]:
        pc = v.get("plugin_config") or {}
        assert set(pc) <= {"api_url", "api_key_env_var"}, pc


def test_rc7_pinned_file_matches_release_hashes_and_rules():
    pin = json.loads((DATA / "genvm_rc7_llm_backends.json").read_text())
    assert pin["sha256"]["config/genvm-module-llm.yaml"].startswith("68fc1853")
    assert pin["lua_tie_break_name_descending"] and pin["lua_priority_descending"]
    assert pin["lua_falls_through_on_any_user_error"] and pin["eq_templates_use_bool_format"]
    assert not pin["backends"]["openai"]["enabled"] and not pin["backends"]["atoma"]["enabled"]
    assert "dev" not in pin["backends"]  # the release build deletes the OpenRouter 'dev' backend


def test_rc7_default_order_bool_drops_anthropic():
    fams = [c.gateway for c in default_rc7_chain(ALL4, "bool")]
    assert fams == ["heurist", "google", "xai"]


def test_rc7_default_order_text_includes_anthropic_third():
    assert [c.gateway for c in default_rc7_chain(ALL4, "text")] == ["heurist", "google", "anthropic", "xai"]


def test_rc7_default_ignores_keys_it_does_not_read():
    assert default_rc7_chain({"OPENROUTERKEY"}) == []
    assert default_rc7_chain({"OPENAIKEY"}) == []          # openai backend is enabled: false
    assert [c.gateway for c in default_rc7_chain({"XAIKEY", "GEMINIKEY"})] == ["google", "xai"]


def test_greybox_openrouter_only_is_one_gateway():
    ch = greybox_release_text_chain({"OPENROUTERKEY"})
    assert len(ch) == 5 and {c.gateway for c in ch} == {"openrouter"}
    ch2 = greybox_release_text_chain({"OPENROUTERKEY", "HEURISTKEY", "IOINTELLIGENCEKEY"})
    assert [c.gateway for c in ch2][-2:] == ["heurist", "ionet"]


def test_candidate_maker_and_open_weight():
    assert Candidate("gpt-oss-120b", "x").maker == "OpenAI" and Candidate("gpt-oss-120b", "x").open_weight
    assert Candidate("unknown-model", "x").maker == "unknown"
