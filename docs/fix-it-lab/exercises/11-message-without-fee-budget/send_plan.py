"""How the app prices a write before sending it. The learner edits this file."""


def fees_for(client, address, function_name, args):
    """Return the fees to send with this write."""
    return client.estimate_transaction_fees()
