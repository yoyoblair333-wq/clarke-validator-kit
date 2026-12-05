"""0.20 style: encode / decode / to_str take their first argument positionally only."""


def run(ctx):
    from genlayer_py.abi import calldata

    blob = calldata.encode({"n": 1})
    value = calldata.decode(blob)
    text = calldata.to_str(value)
    return {"hex": blob.hex(), "text": text}
