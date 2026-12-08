from __future__ import annotations

import os
import statistics
import time
import uuid

import pytest
import redis

from rate_limiter import RateLimiter, RateLimitSubject
from redis_client import RedisClient
from settings import Settings

pytestmark = pytest.mark.perf


@pytest.mark.perf
def test_rate_limiter_latency_smoke():
    """真实 Redis 下的限流延迟采样；没有 Redis 时跳过，不伪造数字。"""
    url = os.getenv("TEST_REDIS_URL", "")
    if not url:
        pytest.skip("未配置 TEST_REDIS_URL")
    raw = redis.Redis.from_url(url, decode_responses=False, protocol=2,
                               socket_connect_timeout=1, socket_timeout=1)
    try:
        raw.ping()
    except Exception as exc:
        pytest.skip("Redis 不可用：%s" % exc)

    prefix = "perf-" + uuid.uuid4().hex[:8]
    settings = Settings(
        redis_url=url,
        cache_key_prefix=prefix,
        rate_limit_backend="redis",
        rate_limit_max_analyses=100000,
    )
    limiter = RateLimiter(RedisClient(url=url), settings)
    subject = [RateLimitSubject("name", "perf-" + prefix, 100000)]

    samples = []
    for _ in range(1000):
        start = time.perf_counter()
        limiter.acquire(subject)
        samples.append((time.perf_counter() - start) * 1000)

    samples.sort()
    p50 = statistics.median(samples)
    p95 = samples[int(len(samples) * 0.95) - 1]
    print("\nrate_limit latency ms: p50=%.3f p95=%.3f n=%d" % (p50, p95, len(samples)))
    assert p50 > 0
    for key in raw.scan_iter(match="*%s*" % prefix, count=100):
        raw.delete(key)
