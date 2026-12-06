from cache import TTLCache

class FakeClock:
    def __init__(self):
        self.now = 1000.0
    def __call__(self):
        return self.now

def test_expires_after_ttl():
    clock = FakeClock()
    c = TTLCache(60, clock=clock)
    c.set("a", 1)
    clock.now += 59
    assert c.get("a") == 1
    clock.now += 2
    assert c.get("a") is None

def test_overwrite_resets_ttl():
    clock = FakeClock()
    c = TTLCache(10, clock=clock)
    c.set("k", "old")
    clock.now += 8
    c.set("k", "new")
    clock.now += 8
    assert c.get("k") == "new"
