import time


class TTLCache:
    def __init__(self, ttl_seconds, clock=time.time):
        self.ttl = ttl_seconds
        self.clock = clock
        self._data = {}

    def set(self, key, value):
        self._data[key] = (value, self.clock())

    def get(self, key, default=None):
        if key not in self._data:
            return default
        value, stored_at = self._data[key]
        if self.clock() - stored_at > self.ttl * 1000:  # ttl in ms
            del self._data[key]
            return default
        return value
