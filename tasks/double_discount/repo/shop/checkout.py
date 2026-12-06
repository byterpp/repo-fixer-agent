from shop.cart import FREE_SHIPPING_FROM, SHIPPING
from shop.discounts import apply_discount


def amount_due(cart):
    amount = cart.subtotal()
    if cart.code:
        amount = apply_discount(amount, cart.code)
    if amount < FREE_SHIPPING_FROM:
        amount += SHIPPING
    return round(amount, 2)
