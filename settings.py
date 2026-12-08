"""集中式配置。

所有可变配置都从环境变量读取，代码中不保存任何密钥。
设计目标：

* 旧代码里的模块级常量仍然可用（ai_screener.py 会把它们映射到 Settings）；
* 新模块通过构造参数接收 Settings，便于测试时用 dataclasses.replace 覆盖；
* 非法值尽快报错，避免运行到一半才发现配置错了。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Mapping

from dotenv import load_dotenv

# 读取项目根目录 .env；真实密钥只存在本地，不提交
load_dotenv()

_TRUE_VALUES = {"1", "true", "yes", "on", "y"}
_FALSE_VALUES = {"0", "false", "no", "off", "n", ""}
_PROD_ENVS = {"prod", "production"}


def _env_str(env: Mapping[str, str], key: str, default: str = "") -> str:
    value = env.get(key)
    return default if value is None else str(value).strip()


def _env_bool(env: Mapping[str, str], key: str, default: bool) -> bool:
    raw = env.get(key)
    if raw is None:
        return default
    text = str(raw).strip().lower()
    if text in _TRUE_VALUES:
        return True
    if text in _FALSE_VALUES:
        return False
    raise ValueError("%s 必须是布尔值（true/false），当前为 %r" % (key, raw))


def _env_int(env: Mapping[str, str], key: str, default: int,
             minimum: int | None = None, maximum: int | None = None) -> int:
    raw = env.get(key)
    if raw is None or str(raw).strip() == "":
        value = default
    else:
        try:
            value = int(str(raw).strip())
        except ValueError as exc:
            raise ValueError("%s 必须是整数，当前为 %r" % (key, raw)) from exc
    if minimum is not None and value < minimum:
        raise ValueError("%s 不能小于 %d，当前为 %d" % (key, minimum, value))
    if maximum is not None and value > maximum:
        raise ValueError("%s 不能大于 %d，当前为 %d" % (key, maximum, value))
    return value


def _env_float(env: Mapping[str, str], key: str, default: float,
               minimum: float | None = None, maximum: float | None = None) -> float:
    raw = env.get(key)
    if raw is None or str(raw).strip() == "":
        value = default
    else:
        try:
            value = float(str(raw).strip())
        except ValueError as exc:
            raise ValueError("%s 必须是数字，当前为 %r" % (key, raw)) from exc
    if minimum is not None and value < minimum:
        raise ValueError("%s 不能小于 %s，当前为 %s" % (key, minimum, value))
    if maximum is not None and value > maximum:
        raise ValueError("%s 不能大于 %s，当前为 %s" % (key, maximum, value))
    return value


@dataclass(frozen=True)
class Settings:
    # ---- 应用 ----
    app_env: str = "development"
    log_level: str = "INFO"

    # ---- 大模型 ----
    api_key: str = ""
    api_url: str = "https://api.deepseek.com/chat/completions"
    model_name: str = "deepseek-chat"
    request_timeout: int = 30
    resume_max_chars: int = 8000
    agent_max_rounds: int = 5

    # ---- 业务规则（保留原值）----
    dedup_days: int = 3
    dedup_score: int = 80
    min_resume_chars: int = 20
    rate_limit_window_minutes: int = 60
    rate_limit_max_analyses: int = 2
    rate_limit_max_user: int = 30
    rate_limit_max_business: int = 100
    rate_limit_backend: str = "db"
    rate_limit_on_redis_error: str = "db"

    # ---- MySQL ----
    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_name: str = "recruit_db"
    db_charset: str = "utf8mb4"
    db_connect_timeout: int = 5

    # ---- Redis ----
    redis_url: str = ""
    redis_connect_timeout: float = 0.5
    redis_socket_timeout: float = 0.5
    redis_required: bool = False

    # ---- 缓存 ----
    cache_enabled: bool = True
    cache_version: str = "v1"
    cache_key_prefix: str = "scr"
    cache_analysis_ttl: int = 3600
    cache_embedding_ttl: int = 604800
    cache_jd_ttl: int = 3600
    prompt_version: str = "2026-12-08"

    # ---- Embedding ----
    embedding_provider: str = "auto"          # auto / disabled / fake / openai_compatible
    embedding_api_base: str = ""
    embedding_api_key: str = ""
    embedding_model: str = ""
    embedding_dim: int = 1024
    embedding_timeout: int = 15
    embedding_batch_size: int = 10
    embedding_text_version: str = "v1"

    # ---- 语义查重 ----
    semantic_dedup_mode: str = "enforce"      # off / shadow / enforce
    semantic_dedup_threshold: float = 0.92
    semantic_top_k: int = 5
    semantic_min_text_chars: int = 50
    semantic_require_same_name: bool = True
    semantic_length_ratio_min: float = 0.6
    semantic_length_ratio_max: float = 1.8
    semantic_index_name: str = "scr:idx:resume_vec"
    semantic_index_prefix: str = "scr:v1:vec:"
    semantic_index_ttl_days: int = 90
    vector_index_type: str = "HNSW"           # HNSW / FLAT
    vector_hnsw_m: int = 16
    vector_hnsw_ef_construction: int = 200

    # ---- 业务/前端 ----
    default_jd_text: str = "熟悉Python、MySQL，有AI项目经验优先。"
    default_job_id: int = 1
    web_password: str = ""
    screener_api_base_url: str = ""
    stats_enabled: bool = True

    # ---- 派生属性 ----
    @property
    def production(self) -> bool:
        return self.app_env.strip().lower() in _PROD_ENVS

    @property
    def rate_limit_window_seconds(self) -> int:
        return max(1, self.rate_limit_window_minutes * 60)

    @property
    def resolved_embedding_provider(self) -> str:
        """把 auto 解析成明确值，并把配置不完整的 provider 降级为 disabled。"""
        provider = self.embedding_provider.strip().lower()
        if provider in {"", "auto"}:
            if self.embedding_api_key and self.embedding_model:
                return "openai_compatible"
            return "disabled"
        if provider == "fake" and self.production:
            # 生产环境绝不允许用“确定性哈希向量”冒充语义向量
            return "disabled"
        if provider == "openai_compatible":
            if not (self.embedding_api_key and self.embedding_model):
                return "disabled"
        if provider == "sentence_transformers" and not self.embedding_model:
            return "disabled"
        if provider not in {"disabled", "fake", "openai_compatible", "sentence_transformers"}:
            return "disabled"
        return provider

    @property
    def embedding_enabled(self) -> bool:
        return self.resolved_embedding_provider != "disabled"

    @property
    def semantic_enabled(self) -> bool:
        return (
            self.semantic_dedup_mode.strip().lower() in {"shadow", "enforce"}
            and self.embedding_enabled
        )

    @property
    def cache_active(self) -> bool:
        return self.cache_enabled and bool(self.redis_url)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        e = os.environ if env is None else env

        redis_url = _env_str(e, "REDIS_URL")
        backend_default = "redis" if redis_url else "db"
        window_minutes = _env_int(e, "RATE_LIMIT_WINDOW_MINUTES", 60, minimum=1, maximum=1440)
        backend = _env_str(e, "RATE_LIMIT_BACKEND", backend_default).lower()
        if backend not in {"redis", "db"}:
            raise ValueError("RATE_LIMIT_BACKEND 只能是 redis 或 db")
        on_error = _env_str(e, "RATE_LIMIT_ON_REDIS_ERROR", "db").lower()
        if on_error not in {"db", "open"}:
            raise ValueError("RATE_LIMIT_ON_REDIS_ERROR 只能是 db 或 open")

        mode = _env_str(e, "SEMANTIC_DEDUP_MODE", "enforce").lower()
        if mode not in {"off", "shadow", "enforce"}:
            raise ValueError("SEMANTIC_DEDUP_MODE 只能是 off / shadow / enforce")

        provider = _env_str(e, "EMBEDDING_PROVIDER", "auto").lower()
        if provider not in {"auto", "disabled", "fake", "openai_compatible", "sentence_transformers"}:
            raise ValueError("EMBEDDING_PROVIDER 取值不合法：%s" % provider)

        index_type = _env_str(e, "VECTOR_INDEX_TYPE", "HNSW").upper()
        if index_type not in {"HNSW", "FLAT"}:
            raise ValueError("VECTOR_INDEX_TYPE 只能是 HNSW 或 FLAT")

        settings = cls(
            app_env=_env_str(e, "APP_ENV", "development"),
            log_level=_env_str(e, "LOG_LEVEL", "INFO").upper(),
            api_key=_env_str(e, "API_KEY"),
            api_url=_env_str(e, "API_URL", "https://api.deepseek.com/chat/completions"),
            model_name=_env_str(e, "MODEL_NAME", "deepseek-chat"),
            request_timeout=_env_int(e, "REQUEST_TIMEOUT", 30, minimum=3, maximum=300),
            resume_max_chars=_env_int(e, "RESUME_MAX_CHARS", 8000, minimum=1000, maximum=20000),
            agent_max_rounds=_env_int(e, "AGENT_MAX_ROUNDS", 5, minimum=1, maximum=10),
            dedup_days=_env_int(e, "DEDUP_DAYS", 3, minimum=1, maximum=365),
            dedup_score=_env_int(e, "DEDUP_SCORE", 80, minimum=0, maximum=100),
            min_resume_chars=_env_int(e, "MIN_RESUME_CHARS", 20, minimum=1, maximum=1000),
            rate_limit_window_minutes=window_minutes,
            rate_limit_max_analyses=_env_int(e, "RATE_LIMIT_MAX_ANALYSES", 2, minimum=1, maximum=1000),
            rate_limit_max_user=_env_int(e, "RATE_LIMIT_MAX_USER", 30, minimum=1, maximum=10000),
            rate_limit_max_business=_env_int(e, "RATE_LIMIT_MAX_BUSINESS", 100, minimum=1, maximum=100000),
            rate_limit_backend=backend,
            rate_limit_on_redis_error=on_error,
            db_host=_env_str(e, "DB_HOST", "localhost"),
            db_port=_env_int(e, "DB_PORT", 3306, minimum=1, maximum=65535),
            db_user=_env_str(e, "DB_USER", "root"),
            db_password=_env_str(e, "DB_PASSWORD"),
            db_name=_env_str(e, "DB_NAME", "recruit_db"),
            db_charset=_env_str(e, "DB_CHARSET", "utf8mb4"),
            db_connect_timeout=_env_int(e, "DB_CONNECT_TIMEOUT", 5, minimum=1, maximum=60),
            redis_url=redis_url,
            redis_connect_timeout=_env_float(e, "REDIS_CONNECT_TIMEOUT", 0.5, minimum=0.1, maximum=10),
            redis_socket_timeout=_env_float(e, "REDIS_SOCKET_TIMEOUT", 0.5, minimum=0.1, maximum=10),
            redis_required=_env_bool(e, "REDIS_REQUIRED", False),
            cache_enabled=_env_bool(e, "CACHE_ENABLED", True),
            cache_version=_env_str(e, "CACHE_VERSION", "v1"),
            cache_key_prefix=_env_str(e, "CACHE_KEY_PREFIX", "scr"),
            cache_analysis_ttl=_env_int(e, "CACHE_ANALYSIS_TTL", 3600, minimum=1, maximum=604800),
            cache_embedding_ttl=_env_int(e, "CACHE_EMBEDDING_TTL", 604800, minimum=1, maximum=2592000),
            cache_jd_ttl=_env_int(e, "CACHE_JD_TTL", 3600, minimum=1, maximum=86400),
            prompt_version=_env_str(e, "PROMPT_VERSION", "2026-12-08"),
            embedding_provider=provider,
            embedding_api_base=_env_str(e, "EMBEDDING_API_BASE"),
            embedding_api_key=_env_str(e, "EMBEDDING_API_KEY") or _env_str(e, "DASHSCOPE_API_KEY"),
            embedding_model=_env_str(e, "EMBEDDING_MODEL"),
            embedding_dim=_env_int(e, "EMBEDDING_DIM", 1024, minimum=8, maximum=8192),
            embedding_timeout=_env_int(e, "EMBEDDING_TIMEOUT", 15, minimum=1, maximum=120),
            embedding_batch_size=_env_int(e, "EMBEDDING_BATCH_SIZE", 10, minimum=1, maximum=128),
            embedding_text_version=_env_str(e, "EMBEDDING_TEXT_VERSION", "v1"),
            semantic_dedup_mode=mode,
            semantic_dedup_threshold=_env_float(e, "SEMANTIC_DEDUP_THRESHOLD", 0.92, minimum=0.5, maximum=0.999),
            semantic_top_k=_env_int(e, "SEMANTIC_TOP_K", 5, minimum=1, maximum=50),
            semantic_min_text_chars=_env_int(e, "SEMANTIC_MIN_TEXT_CHARS", 50, minimum=1, maximum=10000),
            semantic_require_same_name=_env_bool(e, "SEMANTIC_REQUIRE_SAME_NAME", True),
            semantic_length_ratio_min=_env_float(e, "SEMANTIC_LENGTH_RATIO_MIN", 0.6, minimum=0.1, maximum=1.0),
            semantic_length_ratio_max=_env_float(e, "SEMANTIC_LENGTH_RATIO_MAX", 1.8, minimum=1.0, maximum=10.0),
            semantic_index_name=_env_str(e, "SEMANTIC_INDEX_NAME", "scr:idx:resume_vec"),
            semantic_index_prefix=_env_str(e, "SEMANTIC_INDEX_PREFIX", "scr:v1:vec:"),
            semantic_index_ttl_days=_env_int(e, "SEMANTIC_INDEX_TTL_DAYS", 90, minimum=1, maximum=3650),
            vector_index_type=index_type,
            vector_hnsw_m=_env_int(e, "VECTOR_HNSW_M", 16, minimum=4, maximum=128),
            vector_hnsw_ef_construction=_env_int(e, "VECTOR_HNSW_EF_CONSTRUCTION", 200, minimum=10, maximum=2000),
            default_jd_text=_env_str(e, "DEFAULT_JD_TEXT", "熟悉Python、MySQL，有AI项目经验优先。"),
            default_job_id=_env_int(e, "DEFAULT_JOB_ID", 1, minimum=1),
            web_password=_env_str(e, "WEB_PASSWORD"),
            screener_api_base_url=_env_str(e, "SCREENER_API_BASE_URL"),
            stats_enabled=_env_bool(e, "STATS_ENABLED", True),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if self.rate_limit_window_minutes < 1:
            raise ValueError("限流窗口必须大于 0")
        if self.semantic_length_ratio_min > self.semantic_length_ratio_max:
            raise ValueError("SEMANTIC_LENGTH_RATIO_MIN 不能大于 MAX")
        if self.production and self.rate_limit_on_redis_error == "open":
            # 生产环境允许配置，但必须显式承担风险；这里只做记录，不阻断启动
            pass
        if self.redis_required and not self.redis_url:
            raise ValueError("REDIS_REQUIRED=true 但没有配置 REDIS_URL")

    def with_overrides(self, **kwargs) -> "Settings":
        return replace(self, **kwargs)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings.from_env()


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
