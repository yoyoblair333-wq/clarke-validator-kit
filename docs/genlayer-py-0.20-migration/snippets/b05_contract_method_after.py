"""0.20 style: ContractMethod is a TypedDict (isinstance() raises TypeError). Treat schema entries as dicts."""


def run(ctx):
    client, address = ctx["client"], ctx["address"]
    schema = client.get_contract_schema(address)
    entry = schema["methods"]["get_blob"]
    is_method = isinstance(entry, dict) and "readonly" in entry and "ret" in entry
    assert is_method and entry["readonly"] is True
    return {"is_method": is_method, "readonly": entry["readonly"], "ret": entry["ret"]}
