"""0.20 behaviour: the same reply raises GenLayerError("RPC response has no result")."""


def run(ctx):
    chain, address = ctx["chain"], ctx["address"]
    from genlayer_py import create_client
    from genlayer_py.exceptions import GenLayerError

    c = create_client(chain=chain)
    c.provider.make_request = lambda method, params: {"jsonrpc": "2.0", "id": 1}  # simulate a reply with no result
    try:
        c.get_contract_schema(address)
        caught = None
    except (GenLayerError, KeyError) as e:
        caught = type(e).__name__
    assert caught is not None
    return {"caught": caught}
