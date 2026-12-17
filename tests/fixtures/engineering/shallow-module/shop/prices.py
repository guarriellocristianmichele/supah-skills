"""Prices as the shop shows them."""


def to_cents(amount):
    return round(amount * 100)


def add_vat(cents, rate):
    return cents + cents * rate // 100


def label(cents, symbol):
    return "%s%d.%02d" % (symbol, cents // 100, cents % 100)
