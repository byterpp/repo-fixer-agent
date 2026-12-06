from shop.cart import FREE_SHIPPING_FROM, SHIPPING


def amount_due(cart):
    amount = cart.subtotal()  # already includes the discount
    if amount < FREE_SHIPPING_FROM:
        amount += SHIPPING
    return round(amount, 2)
