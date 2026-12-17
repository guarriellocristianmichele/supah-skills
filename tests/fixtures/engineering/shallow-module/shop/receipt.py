from shop.prices import add_vat, label, to_cents


def receipt_footer(payment):
    amount = payment.amount
    return "Paid: " + label(add_vat(to_cents(amount), 22), "€")
