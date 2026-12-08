"""pytest 共享 fixture。"""

from __future__ import annotations

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class FakeRedisClient:
    """把 fakeredis/真实 Redis 包装成 redis_client.RedisClient 的最小接口。"""

    def __init__(self, client, search: bool = False) -> None:
        self.client = client
        self._search = search

    def get(self):
        return self.client

    def search_available(self) -> bool:
        return self._search

    def status(self) -> dict:
        return {"configured": True, "available": True, "search": self._search}

    def close(self) -> None:
        pass


@pytest.fixture
def fake_redis_client():
    fakeredis = pytest.importorskip("fakeredis")
    return FakeRedisClient(fakeredis.FakeStrictRedis(), search=False)
