from __future__ import annotations

import redis
from redis.exceptions import ConnectionError as RedisConnectionError

from rate_limiter import RateLimiter, RateLimitSubject
from settings import Settings


def settings(**overrides):
    base = dict(
        redis_url="redis://fake",
        rate_limit_backend="redis",
        cache_enabled=False,
        rate_limit_window_minutes=60,
        rate_limit_max_analyses=2,
    )
    base.update(overrides)
    return Settings(**base)


def test_limit_two_per_hour(fake_redis_client):
    limiter = RateLimiter(fake_redis_client, settings())
    subject = [RateLimitSubject("name", "张三", 2)]

    first = limiter.acquire(subject)
    second = limiter.acquire(subject)
    third = limiter.acquire(subject)

    assert first.allowed is True
    assert second.allowed is True
    assert third.allowed is False
    assert third.count == 2
    assert third.backend == "redis"
    assert third.reset_ms >= 0


def test_release_rolls_back_slot(fake_redis_client):
    limiter = RateLimiter(fake_redis_client, settings(rate_limit_max_analyses=1))
    subject = [RateLimitSubject("name", "张三", 1)]

    first = limiter.acquire(subject)
    assert first.allowed is True
    assert limiter.acquire(subject).allowed is False

    limiter.release(first.slots)
    assert limiter.acquire(subject).allowed is True


def test_scopes_are_isolated(fake_redis_client):
    limiter = RateLimiter(fake_redis_client, settings(rate_limit_max_analyses=1))
    assert limiter.acquire([RateLimitSubject("name", "张三", 1)]).allowed is True
    assert limiter.acquire([RateLimitSubject("name", "张三", 1)]).allowed is False
    # 用户维度单独计数，不受姓名维度影响
    assert limiter.acquire([RateLimitSubject("user", "u-1", 1)]).allowed is True


def test_peek_does_not_consume(fake_redis_client):
    limiter = RateLimiter(fake_redis_client, settings(rate_limit_max_analyses=2))
    subject = [RateLimitSubject("name", "张三", 2)]
    limiter.acquire(subject)
    peek = limiter.peek(subject)
    assert peek["count"] == 1
    # peek 之后仍可再占用一次
    assert limiter.acquire(subject).allowed is True


def test_db_fallback_uses_existing_counter(fake_redis_client):
    calls = []

    def counter(name, minutes):
        calls.append((name, minutes))
        return 2

    limiter = RateLimiter(
        fake_redis_client,
        settings(rate_limit_backend="db", rate_limit_max_analyses=2),
        db_counter=counter,
    )
    decision = limiter.acquire([RateLimitSubject("name", "张三", 2)])
    assert decision.allowed is False
    assert decision.backend == "db"
    assert decision.count == 2
    assert calls == [("张三", 60)]


def test_redis_error_falls_back_to_db(fake_redis_client):
    class BrokenRedis:
        def register_script(self, script):
            raise RedisConnectionError("redis down")

    class BrokenClient:
        def get(self):
            return BrokenRedis()

    def counter(name, minutes):
        return 1

    limiter = RateLimiter(
        BrokenClient(),
        settings(rate_limit_max_analyses=2, rate_limit_on_redis_error="db"),
        db_counter=counter,
    )
    decision = limiter.acquire([RateLimitSubject("name", "张三", 2)])
    assert decision.allowed is True
    assert decision.backend == "db"
    assert decision.degraded is True
    assert "down" in (decision.error or "")


def test_redis_error_open_mode_allows(fake_redis_client):
    class BrokenRedis:
        def register_script(self, script):
            raise redis.exceptions.ConnectionError("redis down")

    class BrokenClient:
        def get(self):
            return BrokenRedis()

    limiter = RateLimiter(
        BrokenClient(),
        settings(rate_limit_on_redis_error="open"),
    )
    decision = limiter.acquire([RateLimitSubject("name", "张三", 2)])
    assert decision.allowed is True
    assert decision.backend == "open"
    assert decision.degraded is True
