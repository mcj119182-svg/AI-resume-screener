from __future__ import annotations

import time

from redis.commands.search.document import Document
from redis.exceptions import ResponseError

from settings import Settings
from vector_store import VectorStore, pack_vector


class FakeSearch:
    def __init__(self, docs):
        self.docs = docs
        self.calls = []

    def search(self, query, query_params=None):
        self.calls.append((query, query_params))
        return type("Result", (), {"docs": self.docs})()


class FakeRedis:
    def __init__(self, docs=None):
        self.commands = []
        self.hashes = {}
        self.expires = {}
        self.search = FakeSearch(docs or [])

    def execute_command(self, *args):
        self.commands.append(args)
        if args[0] == "FT._LIST":
            return [b"idx"]
        if args[0] == "FT.INFO":
            raise ResponseError("Unknown index name")
        if args[0] == "FT.CREATE":
            return b"OK"
        return None

    def hset(self, key, mapping):
        self.hashes[key] = dict(mapping)
        return len(mapping)

    def expire(self, key, seconds):
        self.expires[key] = seconds

    def ft(self, name):
        return self.search


class FakeClient:
    def __init__(self, redis):
        self.redis = redis

    def get(self):
        return self.redis

    def search_available(self):
        return True


def make_store(fake_redis, dim=8):
    settings = Settings(
        redis_url="redis://fake",
        embedding_provider="fake",
        semantic_dedup_mode="enforce",
        embedding_dim=dim,
        semantic_index_name="test:idx",
        semantic_index_prefix="test:vec:",
        semantic_require_same_name=True,
        semantic_top_k=3,
    )
    return VectorStore(FakeClient(fake_redis), settings)


def test_ensure_index_creates_hnsw_schema():
    redis = FakeRedis()
    store = make_store(redis)
    assert store.ensure_index() is True
    create = [c for c in redis.commands if c[0] == "FT.CREATE"][0]
    joined = " ".join(str(x) for x in create)
    assert "VECTOR HNSW 10" in joined
    assert "DIM 8" in joined
    assert "DISTANCE_METRIC COSINE" in joined
    assert "test:vec:" in joined


def test_upsert_and_search_similarity():
    redis = FakeRedis(docs=[
        Document(id="test:vec:a", resume_hash="a" * 64, candidate_id="1",
                 match_score="88", created_ts=str(time.time() - 86400),
                 text_length="500", vector_score="0.05"),
    ])
    store = make_store(redis)
    assert store.upsert(
        resume_hash="a" * 64,
        name_hash="n" * 32,
        candidate_id=1,
        match_score=88,
        created_ts=time.time(),
        text_length=500,
        vector=[1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    ) is True
    assert "test:vec:" + "a" * 64 in redis.hashes
    assert "embedding" in redis.hashes["test:vec:" + "a" * 64]
    assert redis.expires["test:vec:" + "a" * 64] > 0

    hits = store.search("n" * 32, [1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], 3)
    assert len(hits) == 1
    assert hits[0]["similarity"] == 0.95
    query, params = redis.search.calls[-1]
    assert "@name_hash:{" + "n" * 32 + "}" in query.get_args()[0]
    assert "$vec" in query.get_args()[0]
    assert isinstance(params["vec"], bytes)


def test_upsert_rejects_wrong_dimension():
    redis = FakeRedis()
    store = make_store(redis, dim=8)
    assert store.upsert(
        resume_hash="a" * 64,
        name_hash="n" * 32,
        candidate_id=1,
        match_score=88,
        created_ts=time.time(),
        text_length=10,
        vector=[1.0, 0.0],
    ) is False


def test_pack_vector_is_float32_little_endian():
    packed = pack_vector([1.0, 0.5])
    assert len(packed) == 8
    assert packed[:4] == b"\x00\x00\x80?"
