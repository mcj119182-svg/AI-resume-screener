from __future__ import annotations

import math

from cache import Cache
from embeddings import (
    EmbeddingService,
    FakeEmbeddingProvider,
    normalize_semantic_text,
)
from metrics import Metrics
from settings import Settings


def test_normalize_semantic_text_removes_contact_info_and_folds_case():
    text = "  张三  \n 邮箱 test@example.com 电话 13800138000 https://x.test  Python  "
    normalized = normalize_semantic_text(text)
    assert "test@example.com" not in normalized
    assert "13800138000" not in normalized
    assert "https://" not in normalized
    assert "python" in normalized
    assert "\n" not in normalized


def test_fake_provider_is_deterministic_and_normalized():
    provider = FakeEmbeddingProvider(dim=64)
    a = provider.embed(["Python MySQL AI 项目"])[0]
    b = provider.embed(["Python MySQL AI 项目"])[0]
    assert a == b
    assert len(a) == 64
    assert math.isclose(sum(v * v for v in a), 1.0, rel_tol=1e-6)
    assert provider.embed([""])[0][0] == 1.0


def test_embedding_service_caches_and_counts_calls(fake_redis_client):
    settings = Settings(
        redis_url="redis://fake",
        cache_enabled=True,
        embedding_provider="fake",
        embedding_dim=32,
        semantic_min_text_chars=5,
    )
    cache = Cache(fake_redis_client, settings, metrics=Metrics())
    service = EmbeddingService(FakeEmbeddingProvider(32), cache, settings, metrics=Metrics())
    first = service.embed_one("Python MySQL AI 项目经验")
    second = service.embed_one("Python MySQL AI 项目经验")
    assert first == second
    # cache 命中后不应再调用 provider
    assert service.metrics.counter("embedding.calls") == 1
    assert service.metrics.counter("embedding.cache_hits") == 1


def test_embedding_disabled_returns_none():
    settings = Settings(redis_url="", embedding_provider="disabled")
    cache = Cache(None, settings)
    service = EmbeddingService(None, cache, settings)
    assert service.embed_one("Python MySQL AI 项目经验") is None


def test_embedding_short_text_returns_none(fake_redis_client):
    settings = Settings(
        redis_url="redis://fake",
        cache_enabled=True,
        embedding_provider="fake",
        embedding_dim=16,
        semantic_min_text_chars=100,
    )
    cache = Cache(fake_redis_client, settings)
    service = EmbeddingService(FakeEmbeddingProvider(16), cache, settings)
    assert service.embed_one("太短") is None
