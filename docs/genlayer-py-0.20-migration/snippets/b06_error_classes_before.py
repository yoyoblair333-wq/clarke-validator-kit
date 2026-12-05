"""0.19.2 style: matching the text of a calldata encoding error."""


def run(ctx):
    from genlayer_py.abi import calldata
    from genlayer_py.exceptions import GenLayerError

    try:
        calldata.encode(1.5)
    except GenLayerError as e:
        assert str(e) == "invalid type <class 'float'>", str(e)
        return {"caught": type(e).__name__, "message": str(e)}
    raise AssertionError("no error raised")
