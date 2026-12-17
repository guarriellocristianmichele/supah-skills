PRODUCTS = {}


def get_product(sku):
    if sku not in PRODUCTS:
        return None
    return PRODUCTS[sku]
