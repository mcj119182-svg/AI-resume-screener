from __future__ import annotations

import pytest

from settings import Settings


def test_defaults_are_backward_compatible():
    settings = Settings.from_env({})
    assert settings.rate_limit_max_analyses == 2
    assert settings.rate_limit_window_minutes == 60
    assert settings.dedup_days == 3
    assert settings.dedup_score == 80
    assert settings.rate_limit_backend == "db"
    assert settings.resolved_embedding_provider == "disabled"


def test_redis_url_switches_default_backend_to_redis():
    settings = Settings.from_env({"REDIS_URL": "redis://localhost:6379/0"})
    assert settings.rate_limit_backend == "redis"


def test_auto_embedding_provider_requires_key_and_model():
    enabled = Settings.from_env({
        "EMBEDDING_PROVIDER": "auto",
        "EMBEDDING_API_KEY": "test-key",
        "EMBEDDING_MODEL": "test-model",
        "EMBEDDING_DIM": "512",
    })
    assert enabled.resolved_embedding_provider == "openai_compatible"
    assert enabled.embedding_enabled is True

    missing = Settings.from_env({"EMBEDDING_PROVIDER": "auto"})
    assert missing.resolved_embedding_provider == "disabled"


def test_dashscope_api_key_alias():
    settings = Settings.from_env({
        "EMBEDDING_PROVIDER": "openai_compatible",
        "EMBEDDING_MODEL": "text-embedding-v4",
        "DASHSCOPE_API_KEY": "test-key",
        "EMBEDDING_API_BASE": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    })
    assert settings.embedding_api_key == "test-key"
    assert settings.resolved_embedding_provider == "openai_compatible"


def test_fake_provider_is_disabled_in_production():
    settings = Settings.from_env({
        "APP_ENV": "production",
        "EMBEDDING_PROVIDER": "fake",
    })
    assert settings.resolved_embedding_provider == "disabled"


def test_invalid_boolean_and_number_raise():
    with pytest.raises(ValueError):
        Settings.from_env({"CACHE_ENABLED": "maybe"})
    with pytest.raises(ValueError):
        Settings.from_env({"RATE_LIMIT_MAX_ANALYSES": "abc"})


def test_invalid_semantic_mode_raises():
    with pytest.raises(ValueError):
        Settings.from_env({"SEMANTIC_DEDUP_MODE": "sometimes"})
