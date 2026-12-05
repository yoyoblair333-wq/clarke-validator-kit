"""0.19.2 style: ContractMethod was a plain class, so isinstance() on a schema entry was allowed (and returned False)."""


def run(ctx):
    client, address = ctx["client"], ctx["address"]
    from genlayer_py.types.contracts import ContractMethod

    schema = client.get_contract_schema(address)
    entry = schema["methods"]["get_blob"]
    return {"isinstance": isinstance(entry, ContractMethod), "readonly": entry["readonly"]}
