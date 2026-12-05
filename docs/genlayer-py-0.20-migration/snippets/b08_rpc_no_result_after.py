"""0.20 behaviour: the same reply raises GenLayerError("RPC response has no result")."""


def run(ctx):
    from genlayer_py import create_client
    from genlayer_py.exceptions import GenLayerError

    c = create_client(chain=ctx["chain"])
    c.provider.make_request = lambda method, params: {"jsonrpc": "2.0", "id": 1}
    try:
        c.get_contract_schema(ctx["address"])
    except (GenLayerError, KeyError) as e:
        return {"caught": type(e).__name__}
    raise AssertionError("no error raised")
