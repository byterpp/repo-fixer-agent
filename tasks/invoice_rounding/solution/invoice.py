from decimal import ROUND_HALF_UP, Decimal


class Invoice:
    def __init__(self):
        self.items = []

    def add(self, name, price, qty=1):
        self.items.append((name, Decimal(str(price)), qty))

    def total(self):
        raw = sum((price * qty for _, price, qty in self.items), Decimal("0"))
        return raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
