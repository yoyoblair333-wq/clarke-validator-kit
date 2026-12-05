"""How the app prices a write before sending it."""


def fees_for(client, address, function_name, args):
    """Return the fees to send with this write.

    The write may emit messages, and each message needs its own fee budget, so price this
    exact call from a simulation instead of using the plain estimate.
    """
    return client.estimate_transaction_fees_for_write(
        address=address, function_name=function_name, args=args
    )
