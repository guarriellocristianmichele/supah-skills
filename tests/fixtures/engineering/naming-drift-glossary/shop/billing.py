def invoice_lines(orders, client_id):
    return [(o.order_id, o.total_cents) for o in orders if o.customer_id == client_id]
