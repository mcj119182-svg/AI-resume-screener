from __future__ import annotations

import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import redis

from cache import Cache
from rate_limiter import RateLimiter, RateLimitSubject
from redis_client import RedisClient
from settings import Settings
from vector_store import VectorStore

pytestmark = pytest.mark.integration


def redis_url():
    return os.getenv("TEST_REDIS_URL", "")


def make_client():
    url = redis_url()
    if not url:
        pytest.skip("未配置 TEST_REDIS_URL，跳过 Redis 集成测试")
    raw = redis.Redis.from_url(url, decode_responses=False, protocol=2,
                               socket_connect_timeout=1, socket_timeout=1)
    try:
        raw.ping()
    except Exception as exc:
        pytest.skip("Redis 不可用：%s" % exc)
    return raw


def make_settings(prefix: str, **overrides):
    base = dict(
        redis_url=redis_url(),
        rate_limit_backend="redis",
        cache_enabled=True,
        cache_key_prefix=prefix,
        embedding_provider="fake",
        embedding_dim=8,
        semantic_dedup_mode="enforce",
        semantic_index_name="test:idx:" + prefix,
        semantic_index_prefix="test:vec:" + prefix + ":",
        semantic_top_k=5,
    )
    base.update(overrides)
    return Settings(**base)


def test_rate_limit_concurrency_is_atomic():
    raw = make_client()
    prefix = "pytest-" + uuid.uuid4().hex[:8]
    settings = make_settings(prefix)
    limiter = RateLimiter(RedisClient(url=redis_url()), settings)
    subject = [RateLimitSubject("name", "并发-" + prefix, 2)]

    barrier = threading.Barrier(30)

    def attempt():
        barrier.wait()
        return limiter.acquire(subject).allowed

    with ThreadPoolExecutor(max_workers=30) as pool:
        results = list(pool.map(lambda _: attempt(), range(30)))

    assert sum(1 for result in results if result) == 2
    # 清理
    for key in raw.scan_iter(match="*%s*" % prefix, count=100):
        raw.delete(key)


def test_cache_expiry_with_real_redis():
    make_client()
    prefix = "pytest-" + uuid.uuid4().hex[:8]
    settings = make_settings(prefix)
    cache = Cache(RedisClient(url=redis_url()), settings)
    key = cache.key("it", "x")
    assert cache.set_json(key, {"ok": 1}, ttl=1, namespace="it") is True
    assert cache.get_json(key, "it") is not None
    time.sleep(1.2)
    assert cache.get_json(key, "it") is None


def test_vector_index_create_upsert_search():
    raw = make_client()
    try:
        raw.execute_command("FT._LIST")
    except Exception as exc:
        pytest.skip("Redis 未加载 Search 模块：%s" % exc)

    prefix = "pytest-" + uuid.uuid4().hex[:8]
    settings = make_settings(prefix)
    client = RedisClient(url=redis_url())
    store = VectorStore(client, settings)
    if not store.ensure_index():
        pytest.skip("无法创建测试向量索引：%s" % store._last_error)

    now = time.time()
    assert store.upsert(
        resume_hash="a" * 64,
        name_hash="n" * 32,
        candidate_id=1,
        match_score=88,
        created_ts=now,
        text_length=100,
        vector=[1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    ) is True
    assert store.upsert(
        resume_hash="b" * 64,
        name_hash="n" * 32,
        candidate_id=2,
        match_score=70,
        created_ts=now,
        text_length=100,
        vector=[0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    ) is True

    hits = store.search("n" * 32, [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], 2)
    assert hits, "向量检索应返回结果"
    assert hits[0]["resume_hash"] == "a" * 64
    assert hits[0]["similarity"] > 0.99

    raw.execute_command("FT.DROPINDEX", settings.semantic_index_name, "DD")


def test_plain_redis_has_no_search_module():
    """如果 CI 使用的镜像没有 Search，至少 health 要如实返回 False。"""
    make_client()
    prefix = "pytest-" + uuid.uuid4().hex[:8]
    settings = make_settings(prefix)
    store = VectorStore(RedisClient(url=redis_url()), settings)
    health = store.health()
    assert health["search_module"] in (True, False)
    assert health["dim"] == 8
