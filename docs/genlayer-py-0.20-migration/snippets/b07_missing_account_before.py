"""0.19.2 behaviour: writing without an account failed with AttributeError."""


def run(ctx):
    from genlayer_py import create_client

    bare = create_client(chain=ctx["chain"])
    try:
        bare.write_contract(address=ctx["address"], function_name="set_blob", args=[b""])
    except AttributeError as e:
        return {"caught": "AttributeError", "message": str(e)}
    raise AssertionError("no AttributeError")
