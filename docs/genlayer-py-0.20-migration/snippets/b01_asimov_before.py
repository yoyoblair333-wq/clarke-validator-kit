"""0.19.2 style: the Asimov testnet preset."""


def run(ctx):
    from genlayer_py.chains import testnet_asimov

    return {"chain_id": testnet_asimov.id, "name": testnet_asimov.name}
