"""0.19.2 style: calldata helpers called with keyword arguments."""


def run(ctx):
    from genlayer_py.abi import calldata

    blob = calldata.encode(x={"n": 1})
    value = calldata.decode(mem0=blob)
    text = calldata.to_str(d=value)
    return {"hex": blob.hex(), "text": text}
