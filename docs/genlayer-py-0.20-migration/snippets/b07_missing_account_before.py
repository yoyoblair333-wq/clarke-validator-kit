"""0.19.2 behaviour: writing without an account failed with AttributeError."""


def run(ctx):
    chain, address = ctx["chain"], ctx["address"]
    from genlayer_py import create_client

    bare = create_client(chain=chain)  # no account
    try:
        bare.write_contract(address=address, function_name="set_blob", args=[b""])
        caught = None
    except AttributeError as e:
        caught = f"AttributeError: {e}"
    assert caught is not None
    return {"caught": caught}
