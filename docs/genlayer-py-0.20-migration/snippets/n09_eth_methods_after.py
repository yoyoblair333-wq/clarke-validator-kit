"""Works on 0.19.2, 0.20.0rc1 and main: go through client.w3.eth for plain Ethereum calls."""


def run(ctx):
    client, account = ctx["client"], ctx["account"]
    eth = client.w3.eth
    return {"balance_wei": int(eth.get_balance(account.address)), "block": int(eth.block_number)}
