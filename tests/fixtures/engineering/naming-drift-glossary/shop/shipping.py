def label(order, address_book):
    buyer = address_book[order.customer_id]
    return f"{buyer['name']}\n{buyer['street']}\n{buyer['city']}"
