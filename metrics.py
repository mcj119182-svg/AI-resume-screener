"""轻量指标：线程安全计数器 + 简单耗时统计。

不引入 Prometheus 依赖；`/stats` 直接返回快照，够这个项目用。
多 worker 部署时每个进程各自统计，README 会写明。
"""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Dict


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: Dict[str, float] = defaultdict(float)
        self._timers: Dict[str, Dict[str, float]] = defaultdict(
            lambda: {"count": 0.0, "sum_ms": 0.0, "min_ms": 0.0, "max_ms": 0.0}
        )

    def inc(self, name: str, value: float = 1.0) -> None:
        with self._lock:
            self._counters[name] += value

    def observe_ms(self, name: str, milliseconds: float) -> None:
        with self._lock:
            item = self._timers[name]
            item["count"] += 1
            item["sum_ms"] += milliseconds
            if item["count"] == 1:
                item["min_ms"] = milliseconds
            else:
                item["min_ms"] = min(item["min_ms"], milliseconds)
            item["max_ms"] = max(item["max_ms"], milliseconds)

    def counter(self, name: str) -> float:
        with self._lock:
            return self._counters.get(name, 0.0)

    def snapshot(self) -> dict:
        with self._lock:
            counters = {k: int(v) if float(v).is_integer() else round(v, 4)
                        for k, v in self._counters.items()}
            timers = {}
            for name, item in self._timers.items():
                count = int(item["count"])
                timers[name] = {
                    "count": count,
                    "avg_ms": round(item["sum_ms"] / count, 2) if count else 0.0,
                    "min_ms": round(item["min_ms"], 2) if count else 0.0,
                    "max_ms": round(item["max_ms"], 2) if count else 0.0,
                }
        return {"counters": counters, "timers": timers}

    def reset(self) -> None:
        with self._lock:
            self._counters.clear()
            self._timers.clear()


METRICS = Metrics()
