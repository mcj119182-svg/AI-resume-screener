"""Python 只拥有 Embedding 缓存，不写 Java 的分析缓存或 JD 缓存。"""

from __future__ import annotations

import hashlib
import json
import logging
import re

from app.services.metrics import METRICS, Metrics

logger = logging.getLogger(__name__)


def short_hash(value: str, length: int = 16) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def model_slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", model or "unknown")[:48]


class EmbeddingCache:
    def __init__(self, redis_client, settings, metrics: Metrics = METRICS) -> None:
        self.redis_client = redis_client
        self.settings = settings
        self.metrics = metrics

    def key(self, text_hash: str) -> str:
        return ":".join([
            self.settings.cache_key_prefix, self.settings.cache_version, "embedding",
            self.settings.resolved_embedding_provider, model_slug(self.settings.embedding_model),
            str(self.settings.embedding_dim), self.settings.embedding_text_version, text_hash,
        ])

    def get(self, key: str) -> dict | None:
        client = self.redis_client.get() if self.settings.cache_enabled else None
        if client is None:
            return None
        try:
            raw = client.get(key)
            if raw is None:
                return None
            value = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
            self.metrics.inc("embedding.cache_hits")
            return value if isinstance(value, dict) else None
        except Exception as exc:
            logger.warning("Embedding 缓存读取失败：%s", exc)
            return None

    def set(self, key: str, value: dict) -> bool:
        client = self.redis_client.get() if self.settings.cache_enabled else None
        if client is None:
            return False
        try:
            payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            client.set(key, payload, ex=self.settings.cache_embedding_ttl)
            return True
        except Exception as exc:
            logger.warning("Embedding 缓存写入失败：%s", exc)
            return False

    def delete(self, key: str) -> None:
        client = self.redis_client.get() if self.settings.cache_enabled else None
        if client is not None:
            try:
                client.delete(key)
            except Exception:
                pass
