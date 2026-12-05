"""0.20 style: decoded bytes are plain `bytes`. `bytes(result)` works on both versions."""


def run(ctx):
    client, address = ctx["client"], ctx["address"]
    result = client.read_contract(address=address, function_name="get_blob", args=[])
    return {"type": type(result).__name__, "hex": bytes(result).hex()}
