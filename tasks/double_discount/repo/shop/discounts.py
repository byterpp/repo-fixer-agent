CODES = {"SAVE10": 0.10, "SAVE25": 0.25}


def apply_discount(amount, code):
    """Return the amount after applying the discount code (unknown codes: no discount)."""
    rate = CODES.get(code, 0.0)
    return round(amount * (1 - rate), 2)
