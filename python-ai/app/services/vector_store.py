"""Redis 向量索引（RediSearch / Redis 8 Search）。

普通 Redis 没有 FT.CREATE / FT.SEARCH，`ensure_index()` 会检测并返回 False，
调用方据此关闭语义查重，而限流/缓存仍然可用。

索引里的 name 不是明文，而是 name_hash（sha256 前 32 位），减少 PII 暴露；
相似结果由 Java 按 candidate_id 回业务库读取详情。
"""

from __future__ import annotations

import logging
import struct
import threading
import time
from typing import List, Optional

from redis.commands.search.query import Query
from redis.exceptions import RedisError

from app.services.metrics import METRICS, Metrics

logger = logging.getLogger(__name__)


def pack_vector(vector: List[float]) -> bytes:
    return struct.pack("<%df" % len(vector), *[float(v) for v in vector])


def _as_text(value) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return "" if value is None else str(value)


def _doc_fields(doc) -> dict:
    result = {}
    for key, value in getattr(doc, "__dict__", {}).items():
        if key.startswith("_") or key == "id":
            continue
        result[key] = _as_text(value)
    # redis-py 的 Document 把字段放在 __dict__；部分版本用 payload
    payload = getattr(doc, "payload", None)
    if isinstance(payload, dict):
        for key, value in payload.items():
            result[_as_text(key)] = _as_text(value)
    return result


def _find_dim(value) -> Optional[int]:
    """从 FT.INFO 的嵌套响应里找到 vector 字段的 dim。"""
    if isinstance(value, dict):
        for key, item in value.items():
            if _as_text(key).lower() == "dim":
                try:
                    return int(item)
                except (TypeError, ValueError):
                    pass
            found = _find_dim(item)
            if found is not None:
                return found
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            if _as_text(item).lower() == "dim" and index + 1 < len(value):
                try:
                    return int(value[index + 1])
                except (TypeError, ValueError):
                    pass
            found = _find_dim(item)
            if found is not None:
                return found
    return None


class VectorStore:
    def __init__(self, redis_client, settings, metrics: Metrics = METRICS) -> None:
        self.redis_client = redis_client
        self.settings = settings
        self.metrics = metrics
        self._index_ready = False
        self._last_check = 0.0
        self._last_error: Optional[str] = None
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self.settings.redis_url and self.settings.semantic_enabled)

    def _client(self):
        if not self.enabled:
            return None
        return self.redis_client.get()

    def _create_index(self, client) -> bool:
        attrs = [
            "FT.CREATE", self.settings.semantic_index_name,
            "ON", "HASH",
            "PREFIX", "1", self.settings.semantic_index_prefix,
            "SCHEMA",
            "name_hash", "TAG",
            "job_id", "NUMERIC",
            "jd_hash", "TAG",
            "resume_hash", "TAG",
            "candidate_id", "NUMERIC",
            "match_score", "NUMERIC",
            "created_ts", "NUMERIC",
            "text_length", "NUMERIC",
        ]
        if self.settings.vector_index_type == "FLAT":
            attrs += [
                "embedding", "VECTOR", "FLAT", "6",
                "TYPE", "FLOAT32",
                "DIM", str(self.settings.embedding_dim),
                "DISTANCE_METRIC", "COSINE",
            ]
        else:
            # 10 = 后面 5 组属性 token 数（TYPE/DIM/DISTANCE_METRIC/M/EF_CONSTRUCTION）
            attrs += [
                "embedding", "VECTOR", "HNSW", "10",
                "TYPE", "FLOAT32",
                "DIM", str(self.settings.embedding_dim),
                "DISTANCE_METRIC", "COSINE",
                "M", str(self.settings.vector_hnsw_m),
                "EF_CONSTRUCTION", str(self.settings.vector_hnsw_ef_construction),
            ]
        client.execute_command(*attrs)
        return True

    def ensure_index(self, force: bool = False) -> bool:
        if not self.enabled:
            return False
        client = self._client()
        if client is None:
            return False
        now = time.monotonic()
        with self._lock:
            if self._index_ready and not force:
                return True
            if not force and now - self._last_check < 5:
                return self._index_ready
            self._last_check = now
            try:
                client.execute_command("FT._LIST")
            except RedisError as exc:
                self._last_error = "Redis 未加载 Search 模块：%s" % exc
                logger.warning(self._last_error)
                self._index_ready = False
                return False

            try:
                info = client.execute_command("FT.INFO", self.settings.semantic_index_name)
                dim = _find_dim(info)
                if dim is not None and int(dim) != int(self.settings.embedding_dim):
                    self._last_error = (
                        "向量索引维度不一致：索引=%s 配置=%s；不会自动删除索引，"
                        "请运行 scripts/reindex_vectors.py --recreate"
                        % (dim, self.settings.embedding_dim)
                    )
                    logger.error(self._last_error)
                    self._index_ready = False
                    return False
                self._index_ready = True
                self._last_error = None
                return True
            except RedisError as exc:
                text = str(exc).lower()
                if "unknown index" not in text and "no such index" not in text:
                    self._last_error = str(exc)
                    logger.warning("读取向量索引信息失败：%s", exc)
                    self._index_ready = False
                    return False
                try:
                    self._create_index(client)
                except RedisError as create_exc:
                    if "already exists" in str(create_exc).lower():
                        self._index_ready = True
                        self._last_error = None
                        return True
                    self._last_error = str(create_exc)
                    logger.error("创建向量索引失败：%s", create_exc)
                    self._index_ready = False
                    return False
                self._index_ready = True
                self._last_error = None
                logger.info("已创建 Redis 向量索引 %s（dim=%d）",
                            self.settings.semantic_index_name, self.settings.embedding_dim)
                return True

    def _key(self, resume_hash: str, job_id: int, jd_hash: str) -> str:
        return "%s%s:%s:%s" % (self.settings.semantic_index_prefix, job_id, jd_hash, resume_hash)

    def upsert(
        self,
        resume_hash: str,
        name_hash: str,
        job_id: int,
        jd_hash: str,
        candidate_id: int | None,
        match_score: int,
        created_ts: float,
        text_length: int,
        vector: List[float],
    ) -> bool:
        if not resume_hash or not vector:
            return False
        if len(vector) != self.settings.embedding_dim:
            logger.warning("向量维度 %d 与配置 %d 不一致，跳过索引", len(vector), self.settings.embedding_dim)
            self.metrics.inc("semantic.index_errors")
            return False
        client = self._client()
        if client is None or not self.ensure_index():
            return False
        try:
            key = self._key(resume_hash, job_id, jd_hash)
            client.hset(
                key,
                mapping={
                    "name_hash": name_hash,
                    "resume_hash": resume_hash,
                    "job_id": int(job_id),
                    "jd_hash": jd_hash,
                    "candidate_id": int(candidate_id or 0),
                    "match_score": int(match_score),
                    "created_ts": float(created_ts),
                    "text_length": int(text_length),
                    "embedding": pack_vector(vector),
                },
            )
            client.expire(key, int(self.settings.semantic_index_ttl_days * 86400))
            self.metrics.inc("semantic.indexed")
            return True
        except (RedisError, OSError, TimeoutError, struct.error) as exc:
            logger.warning("写入向量失败：%s", exc)
            self.metrics.inc("semantic.index_errors")
            return False

    def search(self, name_hash: str, vector: List[float], job_id: int, jd_hash: str,
               top_k: int | None = None) -> List[dict]:
        if not vector or len(vector) != self.settings.embedding_dim:
            return []
        client = self._client()
        if client is None or not self.ensure_index():
            return []
        k = int(top_k or self.settings.semantic_top_k)
        try:
            scope = "@job_id:[%d %d] @jd_hash:{%s}" % (job_id, job_id, jd_hash)
            if self.settings.semantic_require_same_name:
                query_text = "(@name_hash:{%s} %s)=>[KNN %d @embedding $vec AS vector_score]" % (
                    name_hash, scope, k)
            else:
                query_text = "(%s)=>[KNN %d @embedding $vec AS vector_score]" % (scope, k)
            query = (
                Query(query_text)
                .sort_by("vector_score")
                .return_fields(
                    "resume_hash", "job_id", "jd_hash", "candidate_id", "match_score",
                    "created_ts", "text_length", "vector_score",
                )
                .dialect(2)
                .paging(0, k)
            )
            result = client.ft(self.settings.semantic_index_name).search(
                query, query_params={"vec": pack_vector(vector)}
            )
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning("向量检索失败：%s", exc)
            self.metrics.inc("semantic.search_errors")
            return []

        hits: List[dict] = []
        for doc in getattr(result, "docs", []) or []:
            fields = _doc_fields(doc)
            try:
                distance = float(fields.get("vector_score", "1"))
                similarity = max(-1.0, min(1.0, 1.0 - distance))
                created_ts = float(fields.get("created_ts") or 0)
                hits.append({
                    "resume_hash": fields.get("resume_hash") or "",
                    "candidate_id": int(float(fields.get("candidate_id") or 0)),
                    "match_score": int(float(fields.get("match_score") or 0)),
                    "created_ts": created_ts,
                    "text_length": int(float(fields.get("text_length") or 0)),
                    "distance": round(distance, 6),
                    "similarity": round(similarity, 6),
                })
            except (TypeError, ValueError):
                continue
        hits.sort(key=lambda item: item["similarity"], reverse=True)
        return hits

    def health(self) -> dict:
        client = self._client()
        search = bool(client and self.redis_client.search_available())
        ready = bool(search and self.ensure_index())
        return {
            "enabled": self.enabled,
            "search_module": search,
            "index": self.settings.semantic_index_name,
            "index_ready": ready,
            "dim": self.settings.embedding_dim,
            "type": self.settings.vector_index_type,
            "last_error": self._last_error,
        }

    def reset(self) -> None:
        self._index_ready = False
        self._last_check = 0.0
        self._last_error = None
