from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def build_client():
    settings = Settings(internal_api_token="test-internal-token", mock_mode=True,
                        semantic_dedup_mode="off", api_key="", redis_url="")
    return TestClient(create_app(settings))


def payload():
    return {
        "resumeText": "姓名：张三\n计算机本科，3 年 Python 后端开发经验，熟悉 Redis、MySQL，负责过简历筛选系统。",
        "jdContent": "招聘 Python 后端工程师，要求熟悉 Python、Redis、MySQL。",
        "jobId": 1, "jobVersion": 1, "jdHash": "a" * 64, "requestId": "req-001",
        "resumeHash": "b" * 64, "candidateName": "张三",
    }


def test_internal_token_required():
    client = build_client()
    assert client.post("/internal/ai/analyze", json=payload()).status_code == 401
    assert client.post("/internal/ai/analyze", json=payload(),
                       headers={"X-Internal-Token": "wrong"}).status_code == 401


def test_mock_analysis_returns_structured_camel_case_response():
    client = build_client()
    response = client.post("/internal/ai/analyze", json=payload(),
                           headers={"X-Internal-Token": "test-internal-token", "X-Request-Id": "trace-001"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "SUCCESS" and body["matchScore"] >= 50
    assert "Python" in body["skills"] and body["matchReasons"]
    assert response.headers["X-Request-Id"] == "trace-001"


def test_validation_error_does_not_echo_resume_text():
    client = build_client()
    bad = payload()
    bad["resumeHash"] = "不是哈希"
    response = client.post("/internal/ai/analyze", json=bad, headers={"X-Internal-Token": "test-internal-token"})
    assert response.status_code == 422
    assert "resumeText" not in response.text


def test_health_is_liveness_endpoint_without_secret():
    client = build_client()
    response = client.get("/health")
    assert response.status_code == 200 and response.json()["status"] == "ok"
    assert "apiKey" not in response.text and "internalToken" not in response.text
