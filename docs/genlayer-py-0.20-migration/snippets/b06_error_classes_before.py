"""0.19.2 style: matching the text of a calldata encoding error."""


def run(ctx):
    from genlayer_py.abi import calldata
    from genlayer_py.exceptions import GenLayerError

    try:
        calldata.encode(1.5)
        message = None
    except GenLayerError as e:
        message = str(e)
    assert message == "invalid type <class 'float'>", message
    return {"message": message}
