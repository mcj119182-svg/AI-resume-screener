"""Redis 连接与熔断。

关键点：

* 普通 Redis 不等于具备向量搜索能力，`search_available()` 会显式探测 `FT._LIST`；
* 任何 Redis 错误都不允许把主流程打崩，调用方拿不到值就按降级策略处理；
* 连续失败后短暂熔断，避免 Redis 宕机时每个请求都卡满超时。
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Optional

import redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class RedisClient:
    def __init__(
        self,
        url: str = "",
        connect_timeout: float = 0.5,
        socket_timeout: float = 0.5,
        required: bool = False,
        failure_threshold: int = 3,
        circuit_open_seconds: float = 30.0,
    ) -> None:
        self.url = (url or "").strip()
        self.connect_timeout = connect_timeout
        self.socket_timeout = socket_timeout
        self.required = required
        self.failure_threshold = max(1, int(failure_threshold))
        self.circuit_open_seconds = max(1.0, float(circuit_open_seconds))

        self._client: Optional[redis.Redis] = None
        self._lock = threading.Lock()
        self._failure_count = 0
        self._circuit_open_until = 0.0
        self._last_error: Optional[str] = None

    @property
    def configured(self) -> bool:
        return bool(self.url)

    def _create_client(self) -> Optional[redis.Redis]:
        if not self.configured:
            return None
        try:
            return redis.Redis.from_url(
                self.url,
                decode_responses=False,
                socket_connect_timeout=self.connect_timeout,
                socket_timeout=self.socket_timeout,
                health_check_interval=30,
                retry_on_timeout=False,
                max_connections=50,
                client_name="ai-resume-screener",
                # redis-py 8 默认 RESP3；显式 RESP2 让 Search 模块返回结构更稳定
                protocol=2,
            )
        except Exception as exc:  # 配置错误（URL 非法等）
            self._last_error = str(exc)
            logger.warning("Redis 客户端创建失败：%s", exc)
            return None

    def get(self) -> Optional[redis.Redis]:
        """返回客户端；未配置或熔断中返回 None。"""
        if not self.configured:
            return None
        if time.monotonic() < self._circuit_open_until:
            return None
        with self._lock:
            if self._client is None:
                self._client = self._create_client()
        return self._client

    def _record_failure(self, exc: Exception) -> None:
        self._last_error = str(exc)
        self._failure_count += 1
        if self._failure_count >= self.failure_threshold:
            self._circuit_open_until = time.monotonic() + self.circuit_open_seconds
            logger.warning(
                "Redis 连续失败 %d 次，熔断 %.0fs：%s",
                self._failure_count, self.circuit_open_seconds, exc,
            )

    def _record_success(self) -> None:
        self._failure_count = 0
        self._last_error = None

    def call(self, func: Callable[[redis.Redis], Any], default: Any = None) -> Any:
        """执行一次 Redis 操作；失败返回 default，不抛异常。"""
        client = self.get()
        if client is None:
            return default
        try:
            value = func(client)
            self._record_success()
            return value
        except (RedisError, OSError, TimeoutError) as exc:
            self._record_failure(exc)
            return default

    def ping(self) -> bool:
        client = self.get()
        if client is None:
            return False
        try:
            client.ping()
            self._record_success()
            return True
        except (RedisError, OSError, TimeoutError) as exc:
            self._record_failure(exc)
            return False

    def search_available(self) -> bool:
        """探测 Redis Search 模块。普通 Redis 会返回 False。"""
        client = self.get()
        if client is None:
            return False
        try:
            client.execute_command("FT._LIST")
            self._record_success()
            return True
        except RedisError as exc:
            # 模块缺失不是连接故障，不触发熔断
            self._last_error = str(exc)
            return False
        except (OSError, TimeoutError) as exc:
            self._record_failure(exc)
            return False

    def status(self) -> dict:
        client = self.get()
        available = False
        if client is not None:
            try:
                client.ping()
                available = True
                self._record_success()
            except (RedisError, OSError, TimeoutError) as exc:
                self._record_failure(exc)
        return {
            "configured": self.configured,
            "available": available,
            "circuit_open": time.monotonic() < self._circuit_open_until,
            "last_error": self._last_error,
        }

    def close(self) -> None:
        with self._lock:
            client = self._client
            self._client = None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass


_default_client: Optional[RedisClient] = None
_default_lock = threading.Lock()


def get_redis_client(settings=None) -> RedisClient:
    """进程级单例；测试可直接构造 RedisClient。"""
    global _default_client
    if _default_client is None:
        if settings is None:
            from app.core.config import get_settings

            settings = get_settings()
        with _default_lock:
            if _default_client is None:
                _default_client = RedisClient(
                    url=settings.redis_url,
                    connect_timeout=settings.redis_connect_timeout,
                    socket_timeout=settings.redis_socket_timeout,
                    required=settings.redis_required,
                )
    return _default_client


def reset_redis_client() -> None:
    global _default_client
    with _default_lock:
        if _default_client is not None:
            _default_client.close()
        _default_client = None
