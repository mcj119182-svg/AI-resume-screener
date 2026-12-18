"""AI 服务配置；这里不包含任何业务数据库连接配置。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping

from dotenv import load_dotenv

load_dotenv()


def _bool(env: Mapping[str, str], key: str, default: bool) -> bool:
    value = env.get(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(env: Mapping[str, str], key: str, default: int) -> int:
    return int(env.get(key, default))


def _float(env: Mapping[str, str], key: str, default: float) -> float:
    return float(env.get(key, default))


@dataclass(frozen=True)
class Settings:
    app_env: str = "development"
    api_key: str = ""
    api_url: str = "https://api.deepseek.com/chat/completions"
    model_name: str = "deepseek-chat"
    request_timeout: int = 90
    agent_max_rounds: int = 5
    resume_max_chars: int = 8000
    internal_api_token: str = "dev-internal-token-change-me"
    mock_mode: bool = False
    redis_url: str = ""
    redis_connect_timeout: float = 0.5
    redis_socket_timeout: float = 0.5
    redis_required: bool = False
    cache_enabled: bool = True
    cache_key_prefix: str = "scr"
    cache_version: str = "ai-v2"
    cache_embedding_ttl: int = 604800
    embedding_provider: str = "auto"
    embedding_api_base: str = ""
    embedding_api_key: str = ""
    embedding_model: str = ""
    embedding_dim: int = 1024
    embedding_timeout: int = 15
    embedding_batch_size: int = 10
    embedding_text_version: str = "v1"
    semantic_dedup_mode: str = "enforce"
    semantic_dedup_threshold: float = 0.92
    semantic_top_k: int = 5
    semantic_min_text_chars: int = 50
    semantic_require_same_name: bool = True
    semantic_length_ratio_min: float = 0.6
    semantic_length_ratio_max: float = 1.8
    semantic_index_name: str = "scr:ai:idx:resume_vec_v2"
    semantic_index_prefix: str = "scr:ai:vec:v2:"
    semantic_index_ttl_days: int = 90
    vector_index_type: str = "HNSW"
    vector_hnsw_m: int = 16
    vector_hnsw_ef_construction: int = 200
    dedup_days: int = 3
    dedup_score: int = 80

    @property
    def production(self) -> bool:
        return self.app_env.lower() in {"prod", "production"}

    @property
    def resolved_embedding_provider(self) -> str:
        provider = self.embedding_provider.lower()
        if provider == "auto":
            return "openai_compatible" if self.embedding_api_key and self.embedding_model else "disabled"
        if provider == "fake" and self.production:
            return "disabled"
        if provider == "openai_compatible" and not (self.embedding_api_base and self.embedding_model):
            return "disabled"
        if provider == "sentence_transformers" and not self.embedding_model:
            return "disabled"
        if provider not in {"disabled", "fake", "openai_compatible", "sentence_transformers"}:
            return "disabled"
        return provider

    @property
    def semantic_enabled(self) -> bool:
        return self.semantic_dedup_mode in {"shadow", "enforce"} and self.resolved_embedding_provider != "disabled"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        e = os.environ if env is None else env
        settings = cls(
            app_env=e.get("APP_ENV", "development"), api_key=e.get("API_KEY", ""),
            api_url=e.get("API_URL", "https://api.deepseek.com/chat/completions"),
            model_name=e.get("MODEL_NAME", "deepseek-chat"),
            request_timeout=_int(e, "REQUEST_TIMEOUT", 90),
            agent_max_rounds=_int(e, "AGENT_MAX_ROUNDS", 5),
            resume_max_chars=_int(e, "RESUME_MAX_CHARS", 8000),
            internal_api_token=e.get("INTERNAL_API_TOKEN", "dev-internal-token-change-me"),
            mock_mode=_bool(e, "AI_MOCK_MODE", False), redis_url=e.get("REDIS_URL", ""),
            redis_connect_timeout=_float(e, "REDIS_CONNECT_TIMEOUT", 0.5),
            redis_socket_timeout=_float(e, "REDIS_SOCKET_TIMEOUT", 0.5),
            redis_required=_bool(e, "REDIS_REQUIRED", False),
            cache_enabled=_bool(e, "CACHE_ENABLED", True),
            cache_key_prefix=e.get("CACHE_KEY_PREFIX", "scr"),
            cache_embedding_ttl=_int(e, "CACHE_EMBEDDING_TTL", 604800),
            embedding_provider=e.get("EMBEDDING_PROVIDER", "auto"),
            embedding_api_base=e.get("EMBEDDING_API_BASE", ""),
            embedding_api_key=e.get("EMBEDDING_API_KEY", e.get("DASHSCOPE_API_KEY", "")),
            embedding_model=e.get("EMBEDDING_MODEL", ""),
            embedding_dim=_int(e, "EMBEDDING_DIM", 1024),
            embedding_timeout=_int(e, "EMBEDDING_TIMEOUT", 15),
            embedding_batch_size=_int(e, "EMBEDDING_BATCH_SIZE", 10),
            semantic_dedup_mode=e.get("SEMANTIC_DEDUP_MODE", "enforce").lower(),
            semantic_dedup_threshold=_float(e, "SEMANTIC_DEDUP_THRESHOLD", 0.92),
            semantic_top_k=_int(e, "SEMANTIC_TOP_K", 5),
            semantic_min_text_chars=_int(e, "SEMANTIC_MIN_TEXT_CHARS", 50),
            semantic_require_same_name=_bool(e, "SEMANTIC_REQUIRE_SAME_NAME", True),
            semantic_length_ratio_min=_float(e, "SEMANTIC_LENGTH_RATIO_MIN", 0.6),
            semantic_length_ratio_max=_float(e, "SEMANTIC_LENGTH_RATIO_MAX", 1.8),
            semantic_index_name=e.get("SEMANTIC_INDEX_NAME", "scr:ai:idx:resume_vec_v2"),
            semantic_index_prefix=e.get("SEMANTIC_INDEX_PREFIX", "scr:ai:vec:v2:"),
            semantic_index_ttl_days=_int(e, "SEMANTIC_INDEX_TTL_DAYS", 90),
            vector_index_type=e.get("VECTOR_INDEX_TYPE", "HNSW").upper(),
            vector_hnsw_m=_int(e, "VECTOR_HNSW_M", 16),
            vector_hnsw_ef_construction=_int(e, "VECTOR_HNSW_EF_CONSTRUCTION", 200),
            dedup_days=_int(e, "DEDUP_DAYS", 3), dedup_score=_int(e, "DEDUP_SCORE", 80),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if self.semantic_dedup_mode not in {"off", "shadow", "enforce"}:
            raise ValueError("SEMANTIC_DEDUP_MODE 只能是 off / shadow / enforce")
        if self.vector_index_type not in {"HNSW", "FLAT"}:
            raise ValueError("VECTOR_INDEX_TYPE 只能是 HNSW / FLAT")
        if self.agent_max_rounds < 1 or self.agent_max_rounds > 10:
            raise ValueError("AGENT_MAX_ROUNDS 必须在 1 到 10 之间")
        if self.production and self.mock_mode:
            raise ValueError("生产环境禁止启用 AI_MOCK_MODE")
        if self.production and self.internal_api_token.startswith("dev-"):
            raise ValueError("生产环境必须修改 INTERNAL_API_TOKEN")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()
