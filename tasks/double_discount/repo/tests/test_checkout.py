from shop.cart import Cart
from shop.checkout import amount_due

def test_no_code():
    c = Cart()
    c.add(30.00, 2)
    assert amount_due(c) == 60.00
