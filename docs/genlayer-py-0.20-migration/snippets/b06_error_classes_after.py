"""0.20 style: errors are EncodingError / DecodingError, still subclasses of GenLayerError. Catch the class, not the text."""


def run(ctx):
    from genlayer_py.abi import calldata
    from genlayer_py.exceptions import GenLayerError

    try:
        calldata.encode(1.5)
        caught = None
    except GenLayerError as e:
        caught = type(e).__name__
    assert caught is not None
    return {"caught": caught}
