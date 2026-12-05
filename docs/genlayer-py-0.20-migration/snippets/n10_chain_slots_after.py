"""Works everywhere: keep your own metadata next to the preset instead of on it (main uses slotted dataclasses)."""


def run(ctx):
    import dataclasses

    chain = dataclasses.replace(ctx["chain"])
    labels = {chain.id: "studio"}
    return {"label": labels[chain.id]}
