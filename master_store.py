"""Bounded in-memory vector masters scoped to a random browser-tab session.

Contains final geometry only, never API keys, request headers or upload bytes.
"""
from collections import OrderedDict
from dataclasses import dataclass, field
import secrets
import threading
import time


class MasterNotFound(ValueError):
    pass


@dataclass
class Master:
    owner: str
    geometry: tuple
    surfaces: dict
    output: dict
    width: float
    created: float = field(default_factory=time.monotonic)


class MasterStore:
    def __init__(self, ttl=1800, capacity=16, per_session=3):
        self.ttl, self.capacity, self.per_session = ttl, capacity, per_session
        self._items: OrderedDict[str, Master] = OrderedDict()
        self._lock = threading.RLock()

    def _expire(self):
        now = time.monotonic()
        for key in list(self._items):
            if now - self._items[key].created > self.ttl:
                del self._items[key]

    def put(self, master):
        with self._lock:
            self._expire()
            owned = [key for key, value in self._items.items() if value.owner == master.owner]
            while len(owned) >= self.per_session:
                self._items.pop(owned.pop(0))
            while len(self._items) >= self.capacity:
                self._items.popitem(last=False)
            key = secrets.token_urlsafe(24)
            self._items[key] = master
            return key

    def get(self, key, owner):
        with self._lock:
            self._expire()
            master = self._items.get(key)
            if master is None or not secrets.compare_digest(master.owner, owner):
                raise MasterNotFound("预览已过期或不属于本页面，请重新进行二维识别。")
            return master
