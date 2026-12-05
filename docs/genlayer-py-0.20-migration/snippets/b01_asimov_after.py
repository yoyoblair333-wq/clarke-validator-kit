"""0.20 style: Asimov is gone. Use Bradbury or Clarke (both chain ID 4221; they differ in contract addresses)."""


def run(ctx):
    from genlayer_py.chains import testnet_bradbury, testnet_clarke

    assert testnet_bradbury.id == testnet_clarke.id == 4221
    return {"bradbury": testnet_bradbury.name, "clarke": testnet_clarke.name,
            "clarke_consensus_main": testnet_clarke.consensus_main_contract["address"]}
