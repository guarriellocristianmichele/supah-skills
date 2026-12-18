from shop.prices import add_vat, label, to_cents


def cart_total(lines):
    amount = sum(line.price * line.quantity for line in lines)
    return label(add_vat(to_cents(amount), 22), "€")
