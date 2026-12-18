"""Embedding 语义查重决策。

SHA-256 负责“完全相同”，这里负责“改写/调格式/换措辞”。
为了避免把正常的不同简历误判为重复，默认同时要求：
  * 同一候选人姓名（name_hash 相同）
  * 余弦相似度 >= 阈值（默认 0.92）
  * 历史分数 > 80
  * 历史记录在 3 天内
  * 文本长度比例在配置区间内
任何一条不满足都不跳过，只把相似简历作为可观测信息返回。
"""

from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field
from typing import List, Optional

from app.services.embedding import EmbeddingService, build_embedding_service, normalize_semantic_text
from app.services.metrics import METRICS, Metrics
from app.services.vector_store import VectorStore

logger = logging.getLogger(__name__)


@dataclass
class SemanticResult:
    checked: bool = False
    skipped: bool = False
    would_skip: bool = False
    mode: str = "off"
    similarity: float = 0.0
    matched_hash: Optional[str] = None
    matched_score: Optional[int] = None
    matched_age_days: Optional[float] = None
    reason: str = "disabled"
    error: Optional[str] = None
    similar_resumes: List[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "checked": self.checked,
            "skipped": self.skipped,
            "would_skip": self.would_skip,
            "mode": self.mode,
            "similarity": round(float(self.similarity), 4),
            "matched_hash": self.matched_hash,
            "matched_score": self.matched_score,
            "matched_age_days": (
                round(self.matched_age_days, 2)
                if self.matched_age_days is not None else None
            ),
            "reason": self.reason,
            "error": self.error,
            "similar_resumes": self.similar_resumes[:3],
        }


def name_hash(name: str) -> str:
    value = str(name or "").strip().lower()
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


class SemanticDedup:
    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        settings,
        metrics: Metrics = METRICS,
    ) -> None:
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.settings = settings
        self.metrics = metrics

    @property
    def enabled(self) -> bool:
        return (
            self.settings.semantic_dedup_mode != "off"
            and self.embedding_service.enabled
            and self.vector_store.enabled
        )

    def check(self, name: str, resume_text: str, resume_hash: str,
              job_id: int, jd_hash: str) -> SemanticResult:
        mode = self.settings.semantic_dedup_mode
        if mode == "off":
            return SemanticResult(mode="off", reason="disabled")
        if not self.embedding_service.enabled:
            return SemanticResult(mode=mode, reason="embedding_disabled")
        if self.settings.semantic_require_same_name and not str(name or "").strip():
            return SemanticResult(mode=mode, reason="no_name")

        normalized = normalize_semantic_text(resume_text)
        if len(normalized) < self.settings.semantic_min_text_chars:
            return SemanticResult(mode=mode, reason="text_too_short")

        vector = self.embedding_service.embed_one(resume_text)
        if vector is None:
            return SemanticResult(mode=mode, reason="embedding_failed")

        current_len = len(normalized)
        nhash = name_hash(name)
        hits = self.vector_store.search(nhash, vector, job_id, jd_hash, self.settings.semantic_top_k)
        self.metrics.inc("semantic.checks")
        if not hits:
            return SemanticResult(checked=True, mode=mode, reason="no_similar")

        now = time.time()
        similar: List[dict] = []
        best: Optional[dict] = None
        for hit in hits:
            age_days = None
            if hit.get("created_ts"):
                age_days = max(0.0, (now - float(hit["created_ts"])) / 86400.0)
            ratio = 1.0
            if hit.get("text_length"):
                ratio = current_len / float(hit["text_length"])
            item = {
                "resume_hash": (hit.get("resume_hash") or "")[:12],
                "similarity": round(float(hit.get("similarity", 0.0)), 4),
                "match_score": int(hit.get("match_score") or 0),
                "age_days": round(age_days, 2) if age_days is not None else None,
                "length_ratio": round(ratio, 3),
            }
            similar.append(item)
            if best is None and self._is_duplicate(hit, age_days, ratio):
                best = dict(hit)
                best["age_days"] = age_days
                best["length_ratio"] = ratio

        if best is None:
            return SemanticResult(
                checked=True,
                mode=mode,
                reason="similar_below_threshold",
                similar_resumes=similar,
            )

        self.metrics.inc("semantic.matches")
        skipped = mode == "enforce"
        if skipped:
            self.metrics.inc("semantic.skipped")
        return SemanticResult(
            checked=True,
            skipped=skipped,
            would_skip=True,
            mode=mode,
            similarity=float(best.get("similarity", 0.0)),
            matched_hash=best.get("resume_hash"),
            matched_score=int(best.get("match_score") or 0),
            matched_age_days=best.get("age_days"),
            reason="semantic_duplicate" if skipped else "semantic_duplicate_shadow",
            similar_resumes=similar,
        )

    def _is_duplicate(self, hit: dict, age_days: Optional[float], ratio: float) -> bool:
        if float(hit.get("similarity", 0.0)) < self.settings.semantic_dedup_threshold:
            return False
        if int(hit.get("match_score") or 0) <= self.settings.dedup_score:
            return False
        if age_days is None or age_days > self.settings.dedup_days:
            return False
        if not (self.settings.semantic_length_ratio_min <= ratio <= self.settings.semantic_length_ratio_max):
            return False
        return True

    def index(
        self,
        resume_hash: str,
        name: str,
        candidate_id: int | None,
        match_score: int,
        resume_text: str,
        job_id: int,
        jd_hash: str,
    ) -> bool:
        if self.settings.semantic_dedup_mode == "off" or not self.enabled:
            return False
        vector = self.embedding_service.embed_one(resume_text)
        if vector is None:
            return False
        normalized = normalize_semantic_text(resume_text)
        return self.vector_store.upsert(
            resume_hash=resume_hash,
            name_hash=name_hash(name),
            job_id=job_id,
            jd_hash=jd_hash,
            candidate_id=candidate_id,
            match_score=match_score,
            created_ts=time.time(),
            text_length=len(normalized),
            vector=vector,
        )


def build_semantic_dedup(settings, redis_client) -> SemanticDedup:
    embedding_service = build_embedding_service(settings, redis_client)
    vector_store = VectorStore(redis_client, settings)
    return SemanticDedup(embedding_service, vector_store, settings)
