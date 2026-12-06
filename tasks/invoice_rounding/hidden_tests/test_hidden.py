from decimal import Decimal
from invoice import Invoice

def test_exact_cents():
    inv = Invoice()
    inv.add("a", 0.10)
    inv.add("b", 0.20)
    assert inv.total() == Decimal("0.30")
    assert str(inv.total()) == "0.30"

def test_round_half_up():
    inv = Invoice()
    inv.add("c", "0.125")
    assert inv.total() == Decimal("0.13")

def test_qty():
    inv = Invoice()
    inv.add("d", "19.99", 3)
    assert inv.total() == Decimal("59.97")

def test_empty():
    assert Invoice().total() == Decimal("0.00")
