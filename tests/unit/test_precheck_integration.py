from __future__ import annotations

import ai_screener
from cache import Cache, analysis_cache_payload
from metrics import Metrics
from rate_limiter import RateLimitDecision, RateLimiter
from semantic_dedup import SemanticResult
from settings import Settings

RESUME = "我叫张三，本科毕业，熟练掌握 Python 和 MySQL，做过两个 AI 项目。"


def _settings(**overrides):
    base = dict(
        redis_url="redis://fake",
        cache_enabled=True,
        rate_limit_backend="redis",
        rate_limit_max_analyses=2,
        semantic_dedup_mode="off",
    )
    base.update(overrides)
    return Settings(**base)


def _disable_db(monkeypatch):
    def boom():
        raise RuntimeError("db down for test")

    monkeypatch.setattr(ai_screener, "get_recruit_connection", boom)


def test_precheck_uses_analysis_cache(monkeypatch, fake_redis_client):
    _disable_db(monkeypatch)
    settings = _settings()
    cache = Cache(fake_redis_client, settings, metrics=Metrics())
    monkeypatch.setattr(ai_screener, "get_cache", lambda: cache)
    monkeypatch.setattr(ai_screener, "get_rate_limiter", lambda: _AllowedLimiter())
    monkeypatch.setattr(ai_screener, "get_semantic_dedup", lambda: _DisabledSemantic())

    job, jd_hash = ai_screener.get_job_and_hash()
    resume_hash = ai_screener.resume_fingerprint(RESUME)
    key = cache.analysis_key(resume_hash, jd_hash)
    data = {"name": "张三", "skills": "Python", "match_score": 88,
            "ai_review": "基础扎实", "resume_hash": resume_hash}
    cache.set_json(key, analysis_cache_payload(data, jd_hash, resume_hash), 60, "analysis")

    pre = ai_screener.precheck_resume(RESUME, verbose=False, enforce_rate_limit=False)
    assert pre["status"] == "ok"
    assert pre["cache_hit"] is True
    assert pre["cached_result"]["match_score"] == 88
    assert pre["cached_result"]["cached"] is True


def test_precheck_third_request_is_rate_limited(monkeypatch, fake_redis_client):
    _disable_db(monkeypatch)
    settings = _settings()
    limiter = RateLimiter(fake_redis_client, settings)
    monkeypatch.setattr(ai_screener, "get_rate_limiter", lambda: limiter)
    monkeypatch.setattr(ai_screener, "get_semantic_dedup", lambda: _DisabledSemantic())

    first = ai_screener.precheck_resume(RESUME, verbose=False, enforce_rate_limit=True)
    second = ai_screener.precheck_resume(RESUME, verbose=False, enforce_rate_limit=True)
    third = ai_screener.precheck_resume(RESUME, verbose=False, enforce_rate_limit=True)

    assert first["status"] == "ok"
    assert second["status"] == "ok"
    assert third["status"] == "too_many_requests"
    assert third["info"]["recent_analyses_1h"] == 2
    assert third["rate_limit"]["backend"] == "redis"


class _AllowedLimiter:
    def acquire(self, subjects):
        return RateLimitDecision(allowed=True, backend="redis", limit=2, count=1, remaining=1)


class _DisabledSemantic:
    enabled = False

    def check(self, *args, **kwargs):
        return SemanticResult(mode="off", reason="disabled")
