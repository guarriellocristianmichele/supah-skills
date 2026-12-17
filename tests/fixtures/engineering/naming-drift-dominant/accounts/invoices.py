from dataclasses import dataclass
from datetime import date


@dataclass
class Invoice:
    number: str
    amount_cents: int
    due: date
    paid: bool = False


def create_invoice(number, amount_cents, due):
    return Invoice(number, amount_cents, due)
