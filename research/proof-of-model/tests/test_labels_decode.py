import base64

from pom.decode import decode_result, seat_tokens
from pom.labels import family_of, gateway_of, maker_of


def test_family_of_router_and_openrouter_labels():
    assert family_of("policy:prd-gpt-6.1-sol") == "gpt-6.1-sol"
    assert family_of("openai/gpt-6.1-sol") == "gpt-6.1-sol"
    assert family_of("policy:prd-deepseek-v4.1-flash-1017") == "deepseek-v4.1-flash"
    assert family_of("google/gemini-3.5-flash-lite") == "gemini-3.5-flash-lite"
    assert family_of(None) is None


def test_maker_of():
    assert maker_of("gpt-oss-120b") == "OpenAI"
    assert maker_of("gemma-4-31b-it") == "Google"
    assert maker_of("claude-sonnet-5.5") == "Anthropic"
    assert maker_of("glm-5.3") == "Zhipu"
    assert maker_of("unknown-x") == "other"


def test_gateway_of():
    assert gateway_of("llm-router", "https://router.ygr.ai") == "llm-router"
    assert gateway_of("openrouter", "https://openrouter.ai/api") == "openrouter"


def test_decode_result_string():
    from genlayer_py.abi import calldata
    raw = b"\x00" + bytes(calldata.encode("hello model"))
    assert decode_result(base64.b64encode(raw).decode()) == "hello model"
    assert decode_result(base64.b64encode(b"\x02idle").decode()) is None
    assert decode_result(None) is None


def test_seat_tokens_sums_calls():
    rec = {"execution_stats": {"llm": {"tokens": {
        "node-0xabc/policy:prd-glm-5.3": {"input": 100, "output": 20},
        "node-0xabc/openai/gpt-6.1-sol": {"input": 5, "output": 1}}}}}
    tin, tout, billed = seat_tokens(rec)
    assert (tin, tout) == (105, 21)
    assert billed == "openai/gpt-6.1-sol|policy:prd-glm-5.3"
    assert seat_tokens({}) == (None, None, None)
