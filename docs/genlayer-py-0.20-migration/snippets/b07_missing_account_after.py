"""0.20 behaviour: the same mistake raises GenLayerError with a clear message. Catch both while you support both versions."""


def run(ctx):
    from genlayer_py import create_client
    from genlayer_py.exceptions import GenLayerError

    bare = create_client(chain=ctx["chain"])
    try:
        bare.write_contract(address=ctx["address"], function_name="set_blob", args=[b""])
    except (GenLayerError, AttributeError) as e:
        return {"caught": type(e).__name__}
    raise AssertionError("no error raised")
