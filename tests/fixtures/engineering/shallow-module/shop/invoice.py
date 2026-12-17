from shop.prices import add_vat, label, to_cents


def invoice_lines(order):
    rows = []
    for line in order.lines:
        amount = line.price * line.quantity
        rows.append((line.name, label(add_vat(to_cents(amount), 22), "€")))
    return rows
