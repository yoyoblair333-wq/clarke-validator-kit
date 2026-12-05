"""0.19.2 behaviour: an RPC reply with no "result" field surfaced as KeyError."""


def run(ctx):
    chain, address = ctx["chain"], ctx["address"]
    from genlayer_py import create_client

    c = create_client(chain=chain)
    c.provider.make_request = lambda method, params: {"jsonrpc": "2.0", "id": 1}  # simulate a reply with no result
    try:
        c.get_contract_schema(address)
        caught = None
    except KeyError as e:
        caught = f"KeyError: {e}"
    assert caught is not None
    return {"caught": caught}
