"""0.20 behaviour: the same mistake raises GenLayerError with a clear message. Catch both while you support both versions."""


def run(ctx):
    chain, address = ctx["chain"], ctx["address"]
    from genlayer_py import create_client
    from genlayer_py.exceptions import GenLayerError

    bare = create_client(chain=chain)  # no account
    try:
        bare.write_contract(address=address, function_name="set_blob", args=[b""])
        caught = None
    except (GenLayerError, AttributeError) as e:
        caught = type(e).__name__
    assert caught is not None
    return {"caught": caught}
