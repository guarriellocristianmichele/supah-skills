from dataclasses import dataclass


@dataclass
class Order:
    order_id: int
    customer_id: int
    total_cents: int


def orders_for_customer(orders, customer_id):
    return [o for o in orders if o.customer_id == customer_id]
