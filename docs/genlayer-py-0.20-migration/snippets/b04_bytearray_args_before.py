"""0.19.2 behaviour: a bytearray argument reached the contract as a list of ints."""


def run(ctx):
    client, address = ctx["client"], ctx["address"]
    received = client.read_contract(address=address, function_name="type_of", args=[bytearray(b"\x00\x01\xff")])
    assert received == "list", f"contract received {received}"
    return {"contract_received": received}
