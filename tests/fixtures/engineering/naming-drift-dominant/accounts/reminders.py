def overdue_invoices(invoices, today):
    return [i for i in invoices if not i.paid and i.due < today]
