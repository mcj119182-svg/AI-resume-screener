"""进程内轻量指标，不记录简历或个人信息。"""

from __future__ import annotations

import threading
from collections import defaultdict


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters = defaultdict(float)

    def inc(self, name: str, value: float = 1.0) -> None:
        with self._lock:
            self._counters[name] += value

    def snapshot(self) -> dict:
        with self._lock:
            return {"counters": dict(self._counters)}


METRICS = Metrics()
