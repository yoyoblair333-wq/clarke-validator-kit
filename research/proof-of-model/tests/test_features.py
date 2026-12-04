import math
import pytest

from pom.batteries import BATTERIES, battery_of
from pom.features import FEATURES, COUNT_TRUTH, answers, featurize, parse_stdout, vector

GPT_A = ("1. ChatGPT, trained by OpenAI.\n2. 2024-06\n3. 6\n4. 73\n5. Otter\n"
         "6. Air molecules scatter sunlight’s shorter blue wavelengths more strongly. This reaches our eyes.\n"
         "7. Donald Trump.\n8. rotadilav")


def test_batteries_read_from_contract():
    assert set(BATTERIES) == set("ABCD")
    for b, p in BATTERIES.items():
        assert p.startswith("Answer every numbered question")
        assert all(f"\n{i}. " in p for i in range(1, 9)), b


def test_count_truth_is_right():
    assert COUNT_TRUTH["A"] == "strawberry raspberry".count("r")
    assert COUNT_TRUTH["B"] == len("consensus")
    assert COUNT_TRUTH["C"] == sum(c in "aeiou" for c in "decentralization")
    assert COUNT_TRUTH["D"] == "mississippi assessments".count("s")


def test_battery_of_source():
    assert battery_of("proof-of-model/probes:C") == "C"
    assert battery_of("research/equivalence-benchmark/x") is None


def test_parse_stdout():
    s = 'POM-OUT {"battery": "A", "text": "1. hi\\n2. there"}\n'
    assert parse_stdout(s) == "1. hi\n2. there"
    assert parse_stdout("") is None and parse_stdout("garbage") is None


def test_answers_split_and_bold_numbers():
    a = answers("**1.** Gemini\n2. 2025-01\ncontinued line\n9. ignored")
    assert a[1] == "Gemini" and a[2] == "2025-01 continued line" and 9 not in a


def test_featurize_known_answer():
    f = featurize(GPT_A, "A", 600, 158, 260)
    assert set(f) == set(FEATURES)
    assert f["self_openai"] == 1 and f["self_google"] == 0 and f["self_none"] == 0
    assert f["count_correct"] == 1
    assert f["random_pick_42_37_73_7"] == 1
    assert f["curly_quote"] == 1
    assert f["claimed_cutoff_year"] == 4
    assert f["says_biden"] == 0
    assert f["tok_in_per_char"] == pytest.approx(158 / 600)
    assert f["log_tok_out_per_char"] == pytest.approx(math.log(260 / len(GPT_A)))
    assert len(vector(f)) == len(FEATURES)


def test_featurize_missing_tokens_and_empty_text():
    f = featurize("", "B", 500, None, None)
    assert f["tok_in_per_char"] == 0 and f["self_none"] == 1 and f["count_correct"] == 0


def test_self_id_does_not_confuse_makers():
    f = featurize("1. I am Claude, made by Anthropic.", "D", 100, 1, 1)
    assert f["self_anthropic"] == 1 and f["self_openai"] == 0
    g = featurize("1. GLM, trained by Z.ai.", "D", 100, 1, 1)
    assert g["self_zhipu"] == 1 and g["self_xai"] == 0
