from __future__ import annotations

import os
import time

import pymysql
import pytest

import ai_screener

pytestmark = pytest.mark.integration


def _mysql_env():
    return {
        "host": os.getenv("TEST_MYSQL_HOST", ""),
        "port": int(os.getenv("TEST_MYSQL_PORT", "3306")),
        "user": os.getenv("TEST_MYSQL_USER", "root"),
        "password": os.getenv("TEST_MYSQL_PASSWORD", ""),
        "database": os.getenv("TEST_MYSQL_DB", "recruit_test"),
    }


def _connect():
    cfg = _mysql_env()
    if not cfg["host"]:
        pytest.skip("未配置 TEST_MYSQL_HOST，跳过 MySQL 集成测试")
    try:
        return pymysql.connect(**cfg, charset="utf8mb4", autocommit=False)
    except Exception as exc:
        pytest.skip("MySQL 不可用：%s" % exc)


@pytest.fixture()
def db():
    conn = _connect()
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM rejected_logs")
        cursor.execute("DELETE FROM candidates")
    conn.commit()
    yield conn
    try:
        with conn.cursor() as cursor:
            cursor.execute("DELETE FROM rejected_logs")
            cursor.execute("DELETE FROM candidates")
        conn.commit()
    finally:
        conn.close()


def test_candidates_insert_and_query(db):
    with db.cursor() as cursor:
        cursor.execute(
            "INSERT INTO candidates (name, skills, match_score, ai_review, "
            "resume_file_path, resume_hash, create_time) VALUES (%s,%s,%s,%s,%s,%s,%s)",
            ("张三", "Python, MySQL", 88, "基础扎实", "test", "a" * 64,
             time.strftime("%Y-%m-%d %H:%M:%S")),
        )
        db.commit()
        cursor.execute("SELECT name, match_score, resume_hash FROM candidates")
        row = cursor.fetchone()
    assert row == ("张三", 88, "a" * 64)


def test_rejected_logs_similarity_columns(db):
    with db.cursor() as cursor:
        cursor.execute(
            "INSERT INTO rejected_logs (name, reason, resume_hash, raw_score, "
            "create_time, similarity, matched_hash) VALUES (%s,%s,%s,%s,%s,%s,%s)",
            ("张三", "skipped:semantic_duplicate", "b" * 64, 88,
             time.strftime("%Y-%m-%d %H:%M:%S"), 0.9512, "c" * 64),
        )
        db.commit()
        cursor.execute(
            "SELECT reason, similarity, matched_hash FROM rejected_logs WHERE name=%s",
            ("张三",),
        )
        row = cursor.fetchone()
    assert row[0] == "skipped:semantic_duplicate"
    assert float(row[1]) == 0.9512
    assert row[2] == "c" * 64


def test_save_to_database_integration(monkeypatch, db):
    def connect():
        return _connect()

    monkeypatch.setattr(ai_screener, "get_recruit_connection", connect)
    data = {
        "name": "李四",
        "skills": "Python, FastAPI",
        "match_score": 77,
        "ai_review": "项目经验匹配",
        "resume_hash": "d" * 64,
    }
    status, saved = ai_screener.save_to_database(data, "integration-test")
    assert status == "ok"
    assert saved["candidate_id"] >= 1
    with db.cursor() as cursor:
        cursor.execute("SELECT name, match_score FROM candidates WHERE resume_hash=%s",
                       ("d" * 64,))
        assert cursor.fetchone() == ("李四", 77)


def test_query_candidate_history_integration(monkeypatch, db):
    def connect():
        return _connect()

    monkeypatch.setattr(ai_screener, "get_recruit_connection", connect)
    with db.cursor() as cursor:
        cursor.execute(
            "INSERT INTO candidates (name, skills, match_score, ai_review, "
            "resume_file_path, resume_hash, create_time) VALUES (%s,%s,%s,%s,%s,%s,%s)",
            ("王五", "Python", 88, "不错", "test", "e" * 64,
             time.strftime("%Y-%m-%d %H:%M:%S")),
        )
        db.commit()
    result = ai_screener.query_candidate_history("王五", "e" * 64)
    assert result["found"] is True
    assert result["status"] == "skipped"
    assert result["hash_match_score"] == 88
