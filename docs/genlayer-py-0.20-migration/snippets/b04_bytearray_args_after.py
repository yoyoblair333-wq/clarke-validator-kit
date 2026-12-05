"""0.20 behaviour: bytearray / memoryview arguments are sent as bytes. Convert explicitly to get one meaning on every version."""


def run(ctx):
    client, address = ctx["client"], ctx["address"]
    buf = bytearray(b"\x00\x01\xff")
    as_bytes = client.read_contract(address=address, function_name="type_of", args=[bytes(buf)])
    as_list = client.read_contract(address=address, function_name="type_of", args=[list(buf)])
    assert (as_bytes, as_list) == ("bytes", "list"), (as_bytes, as_list)
    return {"bytes(buf)": as_bytes, "list(buf)": as_list}
