from invoice import Invoice

def test_single_item():
    inv = Invoice()
    inv.add("pen", "2.50", 2)
    assert inv.total() == 5
