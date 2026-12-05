"""Works on 0.19.2 and 0.20.0rc1: the client is a web3 `Eth` subclass, so Eth methods sit on it directly."""


def run(ctx):
    client, account = ctx["client"], ctx["account"]
    return {"balance_wei": int(client.get_balance(account.address)), "block": int(client.block_number)}
