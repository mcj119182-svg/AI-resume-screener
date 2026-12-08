from __future__ import annotations

import time

from cache import Cache, analysis_cache_payload, is_valid_analysis_payload
from metrics import Metrics
from settings import Settings


def make_cache(fake_redis_client, ttl=60):
    settings = Settings(redis_url="redis://fake", cache_enabled=True, cache_analysis_ttl=ttl)
    return Cache(fake_redis_client, settings, metrics=Metrics())


def test_cache_hit_and_miss(fake_redis_client):
    cache = make_cache(fake_redis_client)
    key = cache.analysis_key("h" * 64, "jd123")
    assert cache.get_json(key, "analysis") is None
    payload = analysis_cache_payload({"name": "张三"}, "jd123", "h" * 64)
    assert cache.set_json(key, payload, 60, "analysis") is True
    got = cache.get_json(key, "analysis")
    assert got["data"]["name"] == "张三"
    stats = cache.stats()["namespaces"]["analysis"]
    assert stats["hit"] == 1
    assert stats["miss"] == 1
    assert stats["hit_rate"] == 0.5


def test_cache_ttl_expires(fake_redis_client):
    cache = make_cache(fake_redis_client)
    key = cache.key("ttl", "x")
    cache.set_json(key, {"ok": 1}, ttl=1, namespace="ttl")
    assert cache.get_json(key, "ttl") is not None
    time.sleep(1.2)
    assert cache.get_json(key, "ttl") is None


def test_cache_corrupt_value_is_deleted(fake_redis_client):
    cache = make_cache(fake_redis_client)
    key = cache.key("bad", "x")
    fake_redis_client.get().set(key, b"not-json")
    assert cache.get_json(key, "bad") is None
    assert fake_redis_client.get().get(key) is None


def test_analysis_key_changes_with_jd_and_model():
    settings = Settings(redis_url="redis://fake", cache_enabled=True, model_name="m1")
    cache = Cache(None, settings)
    assert cache.analysis_key("h" * 64, "jd1") != cache.analysis_key("h" * 64, "jd2")
    settings2 = settings.with_overrides(model_name="m2")
    cache2 = Cache(None, settings2)
    assert cache.analysis_key("h" * 64, "jd1") != cache2.analysis_key("h" * 64, "jd1")


def test_payload_validation_rejects_wrong_hash():
    payload = analysis_cache_payload({"name": "张三"}, "jd123", "a" * 64)
    assert is_valid_analysis_payload(payload, "a" * 64, "jd123") is True
    assert is_valid_analysis_payload(payload, "b" * 64, "jd123") is False
    assert is_valid_analysis_payload(payload, "a" * 64, "jd999") is False
    assert is_valid_analysis_payload({"data": {}}, "a" * 64, "jd123") is False
