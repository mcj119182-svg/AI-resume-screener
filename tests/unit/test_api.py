from __future__ import annotations

import json

from fastapi.testclient import TestClient

import ai_screener
from ai_screener import TOO_MANY_MARKER, ResumeInput, screen_resume_endpoint

VALID_TEXT = "我叫张三，本科毕业，熟练掌握 Python 和 MySQL，做过两个 AI 项目，熟悉 FastAPI。"
VALID_JSON = json.dumps(
    {"name": "张三", "skills": "Python, MySQL", "match_score": 88,
     "ai_review": "基础扎实，建议面试"},
    ensure_ascii=False,
)


def test_screen_endpoint_ok(monkeypatch):
    monkeypatch.setattr(ai_screener, "ask_ai_to_screen", lambda *args, **kwargs: VALID_JSON)
    seen = {}

    def fake_save(data, file_path, resume_text=None, resume_hash=None, job_id=None):
        seen["file_path"] = file_path
        seen["job_id"] = job_id
        return "ok", data

    monkeypatch.setattr(ai_screener, "save_to_database", fake_save)
    client = TestClient(ai_screener.app)
    resp = client.post("/screen_resume", json={"resume_text": VALID_TEXT, "job_id": 1})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["data"]["match_score"] == 88
    assert seen["file_path"] == "API接口调用"
    assert seen["job_id"] == 1


def test_screen_endpoint_ai_error(monkeypatch):
    monkeypatch.setattr(ai_screener, "ask_ai_to_screen", lambda *args, **kwargs: None)
    client = TestClient(ai_screener.app)
    resp = client.post("/screen_resume", json={"resume_text": VALID_TEXT})
    assert resp.status_code == 502
    assert resp.json()["status"] == "ai_error"


def test_screen_endpoint_too_many_sets_http_429(monkeypatch):
    monkeypatch.setattr(ai_screener, "ask_ai_to_screen", lambda *args, **kwargs: TOO_MANY_MARKER)
    monkeypatch.setattr(
        ai_screener,
        "validate_ai_payload",
        lambda *args, **kwargs: ("too_many_requests", {
            "name": "张三", "max_analyses": 2, "recent_analyses_1h": 2,
            "rate_limit_backend": "redis",
        }),
    )
    client = TestClient(ai_screener.app)
    resp = client.post("/screen_resume", json={"resume_text": VALID_TEXT},
                       headers={"X-User-Id": "u-1"})
    assert resp.status_code == 429
    assert resp.headers["X-RateLimit-Limit"] == "2"
    assert resp.headers["X-RateLimit-Backend"] == "redis"


def test_screen_endpoint_accepts_backward_compatible_direct_call(monkeypatch):
    monkeypatch.setattr(ai_screener, "ask_ai_to_screen", lambda *args, **kwargs: VALID_JSON)
    monkeypatch.setattr(ai_screener, "save_to_database", lambda *a, **k: ("ok", a[0]))
    result = screen_resume_endpoint(ResumeInput(resume_text=VALID_TEXT))
    assert result["status"] == "ok"


def test_health_returns_mysql_ok(monkeypatch):
    class FakeCursor:
        def execute(self, sql):
            pass

        def fetchone(self):
            return (1,)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def close(self):
            pass

    class FakeConn:
        def cursor(self):
            return FakeCursor()

        def close(self):
            pass

    monkeypatch.setattr(ai_screener, "get_recruit_connection", lambda: FakeConn())
    client = TestClient(ai_screener.app)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["checks"]["mysql"]["ok"] is True
