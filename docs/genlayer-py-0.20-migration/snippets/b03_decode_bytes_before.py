"""0.19.2 style: a bytes value read from a contract arrives as memoryview, so code calls .tobytes()."""


def run(ctx):
    client, address = ctx["client"], ctx["address"]
    result = client.read_contract(address=address, function_name="get_blob", args=[])
    return {"type": type(result).__name__, "hex": result.tobytes().hex()}
