import functools
import time


def retry(times=3, exceptions=(Exception,), delay=0.0):
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            for attempt in range(1, times):
                try:
                    return fn(*args, **kwargs)
                except Exception:
                    time.sleep(delay)
        return wrapper
    return decorator
