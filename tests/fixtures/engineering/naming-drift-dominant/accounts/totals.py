def outstanding_cents(invoices):
    return sum(i.amount_cents for i in invoices if not i.paid)
