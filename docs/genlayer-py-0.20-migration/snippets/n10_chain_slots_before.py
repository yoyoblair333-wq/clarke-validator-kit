"""Works on 0.19.2 and 0.20.0rc1: tagging a copied chain preset with an extra attribute."""


def run(ctx):
    chain = ctx["chain"]
    import copy

    tagged = copy.copy(chain)
    tagged.my_label = "studio"
    return {"label": tagged.my_label}
