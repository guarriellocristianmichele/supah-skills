def common(a, b):
    """The items of a that are also in b, in a's order."""
    seen = set(b)
    return [x for x in a if x in seen]
