"""0.19.2 behaviour: an RPC reply with no "result" field surfaced as KeyError."""


def run(ctx):
    from genlayer_py import create_client

    c = create_client(chain=ctx["chain"])
    c.provider.make_request = lambda method, params: {"jsonrpc": "2.0", "id": 1}  # a reply with no result
    try:
        c.get_contract_schema(ctx["address"])
    except KeyError as e:
        return {"caught": "KeyError", "key": str(e)}
    raise AssertionError("no KeyError")
