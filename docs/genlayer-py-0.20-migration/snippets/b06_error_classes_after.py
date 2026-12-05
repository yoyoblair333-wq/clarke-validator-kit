"""0.20 style: errors are EncodingError / DecodingError, still subclasses of GenLayerError. Catch the class, not the text."""


def run(ctx):
    from genlayer_py.abi import calldata
    from genlayer_py.exceptions import GenLayerError

    try:
        calldata.encode(1.5)
    except GenLayerError as e:
        return {"caught": type(e).__name__, "is_GenLayerError": True}
    raise AssertionError("no error raised")
