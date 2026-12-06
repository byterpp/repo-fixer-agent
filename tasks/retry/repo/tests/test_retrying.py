from retrying import retry

def test_success_first_time():
    @retry(times=3)
    def ok():
        return 42
    assert ok() == 42
