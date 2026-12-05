"""Works on 0.19.2 and 0.20.0rc1: tagging a copied chain preset with an extra attribute."""


def run(ctx):
    import copy

    chain = copy.copy(ctx["chain"])
    chain.my_label = "studio"
    return {"label": chain.my_label}
