"""Works everywhere: keep your own metadata next to the preset, not on it (main uses slotted dataclasses)."""


def run(ctx):
    chain = ctx["chain"]
    labels = {chain.id: "studio"}
    return {"label": labels[chain.id]}
