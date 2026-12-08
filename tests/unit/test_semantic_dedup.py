from __future__ import annotations

import time

from semantic_dedup import SemanticDedup, name_hash, normalize_semantic_text
from settings import Settings


class StubEmbedding:
    enabled = True

    def embed_one(self, text):
        return [1.0, 0.0]


class StubVectorStore:
    enabled = True

    def __init__(self, hits):
        self.hits = hits
        self.calls = []

    def search(self, nhash, vector, top_k=None):
        self.calls.append((nhash, top_k))
        return list(self.hits)


def make_settings(**overrides):
    base = dict(
        redis_url="redis://fake",
        embedding_provider="fake",
        embedding_dim=2,
        semantic_dedup_mode="enforce",
        semantic_dedup_threshold=0.92,
        semantic_min_text_chars=10,
        dedup_days=3,
        dedup_score=80,
        semantic_length_ratio_min=0.6,
        semantic_length_ratio_max=1.8,
    )
    base.update(overrides)
    return Settings(**base)


def resume_text():
    return "我叫张三，本科毕业，熟练掌握 Python 和 MySQL，做过两个 AI 项目。"


def hit(**overrides):
    text = normalize_semantic_text(resume_text())
    data = {
        "resume_hash": "a" * 64,
        "similarity": 0.95,
        "match_score": 88,
        "created_ts": time.time() - 86400,
        "text_length": len(text),
    }
    data.update(overrides)
    return data


def test_name_hash_stable_and_normalized():
    assert name_hash(" 张三 ") == name_hash("张三")
    assert name_hash("张三") != name_hash("李四")


def test_semantic_duplicate_is_skipped():
    store = StubVectorStore([hit()])
    semantic = SemanticDedup(StubEmbedding(), store, make_settings())
    result = semantic.check("张三", resume_text(), "b" * 64)
    assert result.checked is True
    assert result.skipped is True
    assert result.would_skip is True
    assert result.matched_hash == "a" * 64
    assert result.similarity == 0.95
    assert result.similar_resumes[0]["resume_hash"] == "a" * 12
    assert store.calls[0][0] == name_hash("张三")


def test_low_score_is_not_skipped():
    semantic = SemanticDedup(StubEmbedding(), StubVectorStore([hit(match_score=70)]), make_settings())
    result = semantic.check("张三", resume_text(), "b" * 64)
    assert result.skipped is False
    assert result.would_skip is False


def test_old_record_is_not_skipped():
    semantic = SemanticDedup(
        StubEmbedding(),
        StubVectorStore([hit(created_ts=time.time() - 10 * 86400)]),
        make_settings(),
    )
    result = semantic.check("张三", resume_text(), "b" * 64)
    assert result.skipped is False


def test_length_ratio_guard_blocks_skip():
    semantic = SemanticDedup(
        StubEmbedding(),
        StubVectorStore([hit(text_length=10)]),
        make_settings(),
    )
    result = semantic.check("张三", resume_text(), "b" * 64)
    assert result.skipped is False


def test_threshold_boundary():
    semantic = SemanticDedup(
        StubEmbedding(),
        StubVectorStore([hit(similarity=0.9199)]),
        make_settings(),
    )
    assert semantic.check("张三", resume_text(), "b" * 64).skipped is False

    semantic = SemanticDedup(
        StubEmbedding(),
        StubVectorStore([hit(similarity=0.9200)]),
        make_settings(),
    )
    assert semantic.check("张三", resume_text(), "b" * 64).skipped is True


def test_shadow_mode_does_not_skip():
    semantic = SemanticDedup(
        StubEmbedding(),
        StubVectorStore([hit()]),
        make_settings(semantic_dedup_mode="shadow"),
    )
    result = semantic.check("张三", resume_text(), "b" * 64)
    assert result.skipped is False
    assert result.would_skip is True
    assert result.reason == "semantic_duplicate_shadow"


def test_no_name_and_short_text_return_not_checked():
    semantic = SemanticDedup(StubEmbedding(), StubVectorStore([hit()]), make_settings())
    assert semantic.check("", resume_text(), "b" * 64).checked is False
    assert semantic.check("张三", "太短", "b" * 64).checked is False


def test_index_uses_embedding_and_vector_store():
    class IndexStore(StubVectorStore):
        def __init__(self):
            super().__init__([])
            self.upserts = []

        def upsert(self, **kwargs):
            self.upserts.append(kwargs)
            return True

    store = IndexStore()
    semantic = SemanticDedup(StubEmbedding(), store, make_settings())
    assert semantic.index("a" * 64, "张三", 1, 88, resume_text()) is True
    assert store.upserts[0]["resume_hash"] == "a" * 64
    assert store.upserts[0]["match_score"] == 88
