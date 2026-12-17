def apply_discount(total_cents, code):
    if code == "TEN" and total_cents >= 5000:
        return total_cents - total_cents // 10
    return total_cents
