from cache import TTLCache

def test_set_get():
    c = TTLCache(60)
    c.set("a", 1)
    assert c.get("a") == 1
    assert c.get("missing", "x") == "x"
