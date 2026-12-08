"""Embedding Provider 抽象。

DeepSeek 没有 embeddings 接口，因此这里不绑定任何一家：
* openai_compatible：OpenAI / DashScope 兼容模式 / 硅基流动 / Ollama 等；
* sentence_transformers：可选本地模型（额外依赖，默认不装）；
* fake：确定性的哈希向量，只用于 CI/单测，生产环境自动禁用；
* disabled：未配置时语义查重自动关闭。

注意：fake 不是语义模型，不能拿它证明“语义查重效果”。CI 只验证链路。
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import time
import unicodedata
from typing import List, Optional, Sequence

import requests

from cache import Cache, short_hash
from metrics import METRICS, Metrics

logger = logging.getLogger(__name__)

_CJK_OR_WORD_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class EmbeddingError(RuntimeError):
    pass


def normalize_semantic_text(text: str) -> str:
    """语义用规范化：保留标点/结构，只做编码、大小写、空白、联系方式清理。"""
    value = unicodedata.normalize("NFKC", "" if text is None else str(text))
    value = _CONTROL_RE.sub(" ", value)
    value = value.replace("\u00a0", " ").lower()
    value = _URL_RE.sub(" ", value)
    value = _EMAIL_RE.sub(" ", value)
    value = _PHONE_RE.sub(" ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:6000]


class EmbeddingProvider:
    name = "base"

    @property
    def dim(self) -> int:
        raise NotImplementedError

    def embed(self, texts: Sequence[str]) -> List[List[float]]:
        raise NotImplementedError


class FakeEmbeddingProvider(EmbeddingProvider):
    """确定性 hashing 向量：只用于测试。

    对相同文本稳定，对词面相近的文本相似度更高；它不是语义模型。
    """

    name = "fake"

    def __init__(self, dim: int = 1024) -> None:
        self._dim = max(8, int(dim))

    @property
    def dim(self) -> int:
        return self._dim

    def _vector(self, text: str) -> List[float]:
        tokens = _CJK_OR_WORD_RE.findall(normalize_semantic_text(text))
        vector = [0.0] * self._dim
        if not tokens:
            vector[0] = 1.0
            return vector
        grams = list(tokens)
        grams.extend("%s%s" % (tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1))
        for gram in grams:
            digest = hashlib.blake2b(gram.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest, "big") % self._dim
            weight = 1.0 if len(gram) <= 1 or " " not in gram else 0.5
            vector[index] += weight
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0:
            vector[0] = 1.0
            return vector
        return [v / norm for v in vector]

    def embed(self, texts: Sequence[str]) -> List[List[float]]:
        return [self._vector(t) for t in texts]


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    name = "openai_compatible"

    def __init__(
        self,
        api_base: str,
        api_key: str,
        model: str,
        dim: int,
        timeout: int = 15,
        batch_size: int = 16,
    ) -> None:
        self.api_base = (api_base or "").rstrip("/")
        self.api_key = api_key or ""
        self.model = model
        self._dim = int(dim)
        self.timeout = int(timeout)
        self.batch_size = max(1, int(batch_size))

    @property
    def dim(self) -> int:
        return self._dim

    @property
    def endpoint(self) -> str:
        if not self.api_base:
            raise EmbeddingError("EMBEDDING_API_BASE 未配置")
        if self.api_base.endswith("/embeddings"):
            return self.api_base
        if re.search(r"/v\d+$", self.api_base):
            return self.api_base + "/embeddings"
        return self.api_base + "/v1/embeddings"

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer %s" % self.api_key
        return headers

    def _request_batch(self, batch: Sequence[str]) -> List[List[float]]:
        payload = {"model": self.model, "input": list(batch)}
        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                resp = requests.post(
                    self.endpoint,
                    headers=self._headers(),
                    json=payload,
                    timeout=self.timeout,
                )
                if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(1.0)
                    continue
                resp.raise_for_status()
                body = resp.json()
                data = body.get("data")
                if not isinstance(data, list) or len(data) != len(batch):
                    raise EmbeddingError("Embedding 返回条数不匹配")
                ordered = sorted(data, key=lambda item: item.get("index", 0))
                vectors = []
                for item in ordered:
                    vector = item.get("embedding")
                    if not isinstance(vector, list) or len(vector) != self.dim:
                        raise EmbeddingError(
                            "Embedding 维度不匹配：期望 %d，实际 %s"
                            % (self.dim, len(vector) if isinstance(vector, list) else "N/A")
                        )
                    vectors.append([float(v) for v in vector])
                return vectors
            except (requests.RequestException, ValueError, KeyError, EmbeddingError) as exc:
                last_error = exc
                if attempt == 0:
                    time.sleep(1.0)
                    continue
        raise EmbeddingError("Embedding 请求失败：%s" % last_error)

    def embed(self, texts: Sequence[str]) -> List[List[float]]:
        result: List[List[float]] = []
        values = list(texts)
        for start in range(0, len(values), self.batch_size):
            result.extend(self._request_batch(values[start:start + self.batch_size]))
        return result


class SentenceTransformerProvider(EmbeddingProvider):
    """可选本地模型；未安装 sentence-transformers 时明确报错，不假装可用。"""

    name = "sentence_transformers"

    def __init__(self, model: str, dim: int) -> None:
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
        except ImportError as exc:
            raise EmbeddingError(
                "未安装 sentence-transformers；请安装可选依赖后再使用该 provider"
            ) from exc
        self._model = SentenceTransformer(model)
        self._dim = int(dim)

    @property
    def dim(self) -> int:
        return self._dim

    def embed(self, texts: Sequence[str]) -> List[List[float]]:
        vectors = self._model.encode(list(texts), normalize_embeddings=True)
        return [[float(v) for v in vector] for vector in vectors]


def build_embedding_provider(settings) -> Optional[EmbeddingProvider]:
    provider = settings.resolved_embedding_provider
    if provider == "disabled":
        return None
    if provider == "fake":
        return FakeEmbeddingProvider(dim=settings.embedding_dim)
    if provider == "openai_compatible":
        return OpenAICompatibleEmbeddingProvider(
            api_base=settings.embedding_api_base,
            api_key=settings.embedding_api_key,
            model=settings.embedding_model,
            dim=settings.embedding_dim,
            timeout=settings.embedding_timeout,
            batch_size=settings.embedding_batch_size,
        )
    if provider == "sentence_transformers":
        return SentenceTransformerProvider(settings.embedding_model, settings.embedding_dim)
    return None


class EmbeddingService:
    def __init__(
        self,
        provider: Optional[EmbeddingProvider],
        cache: Cache,
        settings,
        metrics: Metrics = METRICS,
    ) -> None:
        self.provider = provider
        self.cache = cache
        self.settings = settings
        self.metrics = metrics

    @property
    def enabled(self) -> bool:
        return self.provider is not None

    def embed_one(self, text: str) -> Optional[List[float]]:
        if self.provider is None:
            return None
        normalized = normalize_semantic_text(text)
        if len(normalized) < self.settings.semantic_min_text_chars:
            return None
        text_hash = short_hash(normalized, 32)
        key = self.cache.embedding_key(text_hash)
        cached = self.cache.get_json(key, namespace="embedding")
        if cached is not None:
            vector = cached.get("vector")
            if isinstance(vector, list) and len(vector) == self.provider.dim:
                self.metrics.inc("embedding.cache_hits")
                return [float(v) for v in vector]
            self.cache.delete(key)

        try:
            vectors = self.provider.embed([normalized])
        except Exception as exc:
            logger.warning("Embedding 生成失败，语义查重降级：%s", exc)
            self.metrics.inc("embedding.errors")
            return None
        if not vectors or len(vectors[0]) != self.provider.dim:
            logger.warning("Embedding 返回维度异常，语义查重降级")
            self.metrics.inc("embedding.errors")
            return None

        vector = vectors[0]
        self.metrics.inc("embedding.calls")
        self.cache.set_json(
            key,
            {"vector": vector, "model": self.settings.embedding_model,
             "dim": self.provider.dim, "provider": self.provider.name},
            ttl=self.settings.cache_embedding_ttl,
            namespace="embedding",
        )
        return vector


def build_embedding_service(settings, redis_client) -> EmbeddingService:
    cache = Cache(redis_client, settings)
    return EmbeddingService(build_embedding_provider(settings), cache, settings)


def parse_embedding_cache_value(raw: bytes) -> Optional[list]:
    try:
        value = json.loads(raw.decode("utf-8"))
        return value.get("vector") if isinstance(value, dict) else None
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        return None
