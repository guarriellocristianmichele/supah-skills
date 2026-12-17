import csv


def write_bills(bills, path):
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        for bill in bills:
            writer.writerow([bill.number, bill.amount_cents, bill.due.isoformat()])
