from shop import discount


def checkout(total_cents, code):
    return discount.apply_discount(total_cents, code)
