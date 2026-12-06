from shop.discounts import apply_discount

SHIPPING = 9.99
FREE_SHIPPING_FROM = 50.00


class Cart:
    def __init__(self):
        self.lines = []
        self.code = None

    def add(self, price, qty=1):
        self.lines.append((price, qty))

    def use_code(self, code):
        self.code = code

    def subtotal(self):
        total = sum(p * q for p, q in self.lines)
        if self.code:
            total = apply_discount(total, self.code)
        return round(total, 2)
