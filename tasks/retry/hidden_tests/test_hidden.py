import pytest
from retrying import retry

def flaky(fail_times, exc=ValueError):
    calls = {"n": 0}
    def fn():
        calls["n"] += 1
        if calls["n"] <= fail_times:
            raise exc("boom")
        return "ok"
    return fn, calls

def test_succeeds_on_last_attempt():
    fn, calls = flaky(2)
    assert retry(times=3)(fn)() == "ok"
    assert calls["n"] == 3

def test_raises_last_error():
    fn, calls = flaky(5)
    with pytest.raises(ValueError):
        retry(times=3)(fn)()
    assert calls["n"] == 3

def test_only_listed_exceptions_retried():
    fn, calls = flaky(5, exc=KeyError)
    with pytest.raises(KeyError):
        retry(times=3, exceptions=(ValueError,))(fn)()
    assert calls["n"] == 1
