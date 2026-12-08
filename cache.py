"""Redis 缓存封装。

只缓存三类东西：
1. 分析结果（按 简历哈希 + JD 哈希 + 模型 + Prompt 版本）；
2. Embedding 向量（按 文本哈希 + provider/model/dim）；
3. 岗位 JD（按 job_id + version）。

不缓存简历原文，不缓存被拒绝结果，不做负缓存。
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from typing import Any, Optional

from metrics import METRICS, Metrics

logger = logging.getLogger(__name__)

_SAFE_SLUG_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def short_hash(value: str, length: int = 16) -> str:
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:length]


def model_slug(model: str) -> str:
    text = _SAFE_SLUG_RE.sub("_", str(model or "unknown").strip())
    return text[:48] or "unknown"


class Cache:
    def __init__(self, redis_client, settings, metrics: Metrics = METRICS) -> None:
        self.redis_client = redis_client
        self.settings = settings
        self.metrics = metrics

    @property
    def enabled(self) -> bool:
        return bool(self.settings.cache_enabled and self.settings.redis_url)

    def _client(self):
        if not self.enabled:
            return None
        return self.redis_client.get()

    def key(self, namespace: str, *parts: str) -> str:
        clean = [str(p) for p in parts if str(p) != ""]
        return "%s:%s:%s:%s" % (
            self.settings.cache_key_prefix,
            self.settings.cache_version,
            namespace,
            ":".join(clean),
        )

    # ------------------------------------------------------------------
    # 业务 key
    # ------------------------------------------------------------------
    def analysis_key(self, resume_hash: str, jd_hash: str) -> str:
        return self.key(
            "analysis",
            self.settings.prompt_version,
            model_slug(self.settings.model_name),
            jd_hash or "nojd",
            resume_hash or "nohash",
        )

    def embedding_key(self, text_hash: str) -> str:
        return self.key(
            "emb",
            self.settings.resolved_embedding_provider,
            model_slug(self.settings.embedding_model),
            str(self.settings.embedding_dim),
            self.settings.embedding_text_version,
            text_hash,
        )

    def jd_key(self, job_id: int | str, version: int | str) -> str:
        return self.key("jd", str(job_id), str(version))

    # ------------------------------------------------------------------
    # JSON
    # ------------------------------------------------------------------
    def get_json(self, key: str, namespace: str = "generic") -> Optional[dict]:
        client = self._client()
        if client is None:
            self.metrics.inc("cache.miss.%s" % namespace)
            return None
        try:
            raw = client.get(key)
        except Exception as exc:
            logger.warning("Redis 缓存读取失败（%s）：%s", namespace, exc)
            self.metrics.inc("cache.error.%s" % namespace)
            return None
        if raw is None:
            self.metrics.inc("cache.miss.%s" % namespace)
            return None
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("缓存值损坏，删除后按 miss 处理（%s）：%s", key, exc)
            self.delete(key)
            self.metrics.inc("cache.miss.%s" % namespace)
            return None
        if not isinstance(value, dict):
            self.delete(key)
            self.metrics.inc("cache.miss.%s" % namespace)
            return None
        self.metrics.inc("cache.hit.%s" % namespace)
        return value

    def set_json(self, key: str, value: dict, ttl: int, namespace: str = "generic") -> bool:
        client = self._client()
        if client is None:
            return False
        try:
            payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            client.set(key, payload, ex=max(1, int(ttl)))
            self.metrics.inc("cache.set.%s" % namespace)
            return True
        except Exception as exc:
            logger.warning("Redis 缓存写入失败（%s）：%s", namespace, exc)
            self.metrics.inc("cache.error.%s" % namespace)
            return False

    # ------------------------------------------------------------------
    # bytes（给需要紧凑存储的调用方）
    # ------------------------------------------------------------------
    def get_bytes(self, key: str, namespace: str = "generic") -> Optional[bytes]:
        client = self._client()
        if client is None:
            self.metrics.inc("cache.miss.%s" % namespace)
            return None
        try:
            value = client.get(key)
        except Exception as exc:
            logger.warning("Redis 缓存读取失败（%s）：%s", namespace, exc)
            self.metrics.inc("cache.error.%s" % namespace)
            return None
        if value is None:
            self.metrics.inc("cache.miss.%s" % namespace)
            return None
        self.metrics.inc("cache.hit.%s" % namespace)
        return value if isinstance(value, bytes) else str(value).encode("utf-8")

    def set_bytes(self, key: str, value: bytes, ttl: int, namespace: str = "generic") -> bool:
        client = self._client()
        if client is None:
            return False
        try:
            client.set(key, value, ex=max(1, int(ttl)))
            self.metrics.inc("cache.set.%s" % namespace)
            return True
        except Exception as exc:
            logger.warning("Redis 缓存写入失败（%s）：%s", namespace, exc)
            self.metrics.inc("cache.error.%s" % namespace)
            return False

    def delete(self, key: str) -> bool:
        client = self._client()
        if client is None:
            return False
        try:
            client.delete(key)
            return True
        except Exception:
            return False

    def invalidate_jd(self, job_id: int | str) -> int:
        """JD 更新后按前缀删除；用 SCAN 不用 KEYS。"""
        client = self._client()
        if client is None:
            return 0
        prefix = self.key("jd", str(job_id), "")
        deleted = 0
        try:
            for key in client.scan_iter(match=prefix + "*", count=100):
                client.delete(key)
                deleted += 1
        except Exception as exc:
            logger.warning("JD 缓存清理失败：%s", exc)
        return deleted

    def stats(self) -> dict:
        snap = self.metrics.snapshot()["counters"]
        result = {}
        for name, value in snap.items():
            if not (name.startswith("cache.hit.") or name.startswith("cache.miss.")):
                continue
            parts = name.split(".", 2)
            if len(parts) != 3:
                continue
            _, kind, namespace = parts
            item = result.setdefault(namespace, {"hit": 0, "miss": 0, "hit_rate": 0.0})
            item[kind] = int(value)
        for item in result.values():
            total = item["hit"] + item["miss"]
            item["hit_rate"] = round(item["hit"] / total, 4) if total else 0.0
        return {"enabled": self.enabled, "namespaces": result}


def analysis_cache_payload(data: dict, jd_hash: str, resume_hash: str) -> dict:
    return {
        "cache_version": 1,
        "resume_hash": resume_hash,
        "jd_hash": jd_hash,
        "data": data,
        "cached_at": int(time.time()),
    }


def is_valid_analysis_payload(payload: Any, resume_hash: str, jd_hash: str) -> bool:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        return False
    if payload.get("cache_version") != 1:
        return False
    if payload.get("resume_hash") != resume_hash:
        return False
    if payload.get("jd_hash") != jd_hash:
        return False
    return True
