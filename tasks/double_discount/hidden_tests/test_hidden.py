from shop.cart import Cart
from shop.checkout import amount_due

def cart(total, code=None):
    c = Cart()
    c.add(total)
    if code:
        c.use_code(code)
    return c

def test_discount_once():
    assert amount_due(cart(100.00, "SAVE10")) == 90.00
    assert amount_due(cart(100.00, "SAVE25")) == 75.00

def test_shipping_after_discount():
    assert amount_due(cart(52.00, "SAVE10")) == 56.79   # 46.80 + 9.99
    assert amount_due(cart(40.00)) == 49.99

def test_subtotal_shows_discount():
    assert cart(100.00, "SAVE10").subtotal() == 90.00

def test_unknown_code():
    assert amount_due(cart(100.00, "NOPE")) == 100.00
