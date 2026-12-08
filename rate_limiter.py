"""Redis 分布式限流（Lua 原子滑动窗口）。

为什么不用 GET + INCR：
    并发下两个请求可能同时读到 count < limit，然后各自放行，限流形同虚设。
    这里把「清理过期 + 计数 + 判断 + 写入 + 续期」放在同一个 Lua 脚本里，
    Redis 单线程执行，天然原子。

降级：
    Redis 不可用时回退到原有的 MySQL 计数（RATE_LIMIT_ON_REDIS_ERROR=db），
    或明确放行（=open）。回退计数不是原子的，会在响应头/日志里标注。
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional, Sequence

from redis.exceptions import RedisError

from metrics import METRICS, Metrics

logger = logging.getLogger(__name__)

# KEYS[1] = 限流 key
# ARGV[1] = window_ms, ARGV[2] = limit, ARGV[3] = member
# 返回 {allowed(0/1), count, reset_ms}
SLIDING_WINDOW_LUA = r"""
local key = KEYS[1]
local window = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local member = ARGV[3]

local t = redis.call('TIME')
local now_ms = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)

redis.call('ZREMRANGEBYSCORE', key, 0, now_ms - window)
local count = redis.call('ZCARD', key)

if count >= limit then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local reset_ms = window
    if oldest[2] then
        reset_ms = math.max(0, tonumber(oldest[2]) + window - now_ms)
    end
    return {0, count, reset_ms}
end

redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window + 1000)
return {1, count + 1, window}
"""


@dataclass(frozen=True)
class RateLimitSubject:
    scope: str          # name / user / business
    value: str
    limit: int


@dataclass
class RateLimitDecision:
    allowed: bool
    scope: str = ""
    limit: int = 0
    count: int = 0
    remaining: int = 0
    reset_ms: int = 0
    backend: str = "none"          # redis / db / open / none
    degraded: bool = False
    error: Optional[str] = None
    slots: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "scope": self.scope,
            "limit": self.limit,
            "count": self.count,
            "remaining": self.remaining,
            "reset_ms": self.reset_ms,
            "backend": self.backend,
            "degraded": self.degraded,
            "error": self.error,
        }


class RateLimiter:
    def __init__(
        self,
        redis_client,
        settings,
        db_counter: Optional[Callable[[str, int], int]] = None,
        metrics: Metrics = METRICS,
    ) -> None:
        self.redis_client = redis_client
        self.settings = settings
        self.db_counter = db_counter
        self.metrics = metrics
        self._scripts: dict[int, object] = {}

    # ------------------------------------------------------------------
    # key / script
    # ------------------------------------------------------------------
    def _key(self, scope: str, value: str) -> str:
        digest = hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:24]
        prefix = self.settings.cache_key_prefix
        version = self.settings.cache_version
        return "%s:%s:rl:%s:%s" % (prefix, version, scope, digest)

    def _script(self, client):
        key = id(client)
        script = self._scripts.get(key)
        if script is None:
            script = client.register_script(SLIDING_WINDOW_LUA)
            self._scripts[key] = script
        return script

    # ------------------------------------------------------------------
    # acquire / release / peek
    # ------------------------------------------------------------------
    def acquire(self, subjects: Iterable[RateLimitSubject]) -> RateLimitDecision:
        active = [s for s in subjects if s.value and s.limit > 0]
        if not active:
            return RateLimitDecision(allowed=True, backend="none")

        if self.settings.rate_limit_backend == "db":
            return self._fallback(active, reason="configured-db")

        client = self.redis_client.get() if self.redis_client else None
        if client is None:
            return self._redis_unavailable(active, "Redis 未配置或当前熔断")

        slots: list[tuple[str, str]] = []
        try:
            script = self._script(client)
            for subject in active:
                key = self._key(subject.scope, subject.value)
                member = uuid.uuid4().hex
                result = script(
                    keys=[key],
                    args=[
                        int(self.settings.rate_limit_window_seconds * 1000),
                        int(subject.limit),
                        member,
                    ],
                    client=client,
                )
                allowed, count, reset_ms = int(result[0]), int(result[1]), int(result[2])
                if not allowed:
                    self._release_slots(client, slots)
                    self.metrics.inc("ratelimit.denied")
                    return RateLimitDecision(
                        allowed=False,
                        scope=subject.scope,
                        limit=subject.limit,
                        count=count,
                        remaining=0,
                        reset_ms=reset_ms,
                        backend="redis",
                    )
                slots.append((key, member))

            self.metrics.inc("ratelimit.allowed")
            first = active[0]
            # count 取第一个主体的窗口内计数；多维度时用于展示
            count = self._peek_redis(client, first)
            return RateLimitDecision(
                allowed=True,
                scope=first.scope,
                limit=first.limit,
                count=count,
                remaining=max(0, first.limit - count),
                reset_ms=self.settings.rate_limit_window_seconds * 1000,
                backend="redis",
                slots=tuple(slots),
            )
        except (RedisError, OSError, TimeoutError, ValueError, TypeError) as exc:
            logger.warning("Redis 限流失败，按配置降级：%s", exc)
            self._release_slots(client, slots)
            self.metrics.inc("ratelimit.error")
            return self._redis_unavailable(active, str(exc))

    def release(self, slots: Sequence[tuple[str, str]] | None) -> None:
        """模型调用失败等场景回滚名额；best-effort。"""
        if not slots:
            return
        client = self.redis_client.get() if self.redis_client else None
        if client is None:
            return
        self._release_slots(client, list(slots))

    def peek(self, subjects: Iterable[RateLimitSubject]) -> dict:
        """只读查询，不占用名额。用于生成 429 的现状描述。"""
        active = [s for s in subjects if s.value and s.limit > 0]
        if not active:
            return {"backend": "none", "count": 0, "limit": 0}
        if self.settings.rate_limit_backend == "db" or self.redis_client is None:
            decision = self._fallback(active, reason="peek")
            return decision.to_dict()
        client = self.redis_client.get()
        if client is None:
            decision = self._fallback(active, reason="peek")
            return decision.to_dict()
        try:
            first = active[0]
            count = self._peek_redis(client, first)
            return {
                "backend": "redis",
                "scope": first.scope,
                "count": count,
                "limit": first.limit,
                "remaining": max(0, first.limit - count),
            }
        except (RedisError, OSError, TimeoutError) as exc:
            logger.debug("Redis 限流 peek 失败：%s", exc)
            return self._fallback(active, reason="peek-error").to_dict()

    def _peek_redis(self, client, subject: RateLimitSubject) -> int:
        key = self._key(subject.scope, subject.value)
        now = client.time()
        now_ms = int(now[0]) * 1000 + int(now[1]) // 1000
        value = client.zcount(key, now_ms - self.settings.rate_limit_window_seconds * 1000, "+inf")
        return int(value or 0)

    def _release_slots(self, client, slots: list[tuple[str, str]]) -> None:
        for key, member in slots:
            try:
                client.zrem(key, member)
            except (RedisError, OSError, TimeoutError):
                pass
        slots.clear()

    # ------------------------------------------------------------------
    # fallback
    # ------------------------------------------------------------------
    def _redis_unavailable(self, active: list[RateLimitSubject], reason: str) -> RateLimitDecision:
        mode = self.settings.rate_limit_on_redis_error
        if mode == "open":
            self.metrics.inc("ratelimit.fallback_open")
            return RateLimitDecision(
                allowed=True,
                scope=active[0].scope,
                limit=active[0].limit,
                remaining=active[0].limit,
                backend="open",
                degraded=True,
                error=reason,
            )
        self.metrics.inc("ratelimit.fallback_db")
        return self._fallback(active, reason=reason)

    def _fallback(self, active: list[RateLimitSubject], reason: str) -> RateLimitDecision:
        """MySQL 计数回退。只有 name 维度有现成计数；user/business 无法回退时放行并标注。"""
        degraded = reason not in {"configured-db"}
        for subject in active:
            if subject.scope != "name" or self.db_counter is None:
                continue
            try:
                count = int(self.db_counter(subject.value, self.settings.rate_limit_window_minutes))
            except Exception as exc:  # 回退计数失败也不能让主流程崩
                logger.warning("MySQL 限流回退计数失败，放行：%s", exc)
                self.metrics.inc("ratelimit.fallback_error")
                return RateLimitDecision(
                    allowed=True,
                    scope=subject.scope,
                    limit=subject.limit,
                    remaining=subject.limit,
                    backend="open",
                    degraded=True,
                    error=str(exc),
                )
            if count >= subject.limit:
                self.metrics.inc("ratelimit.denied")
                return RateLimitDecision(
                    allowed=False,
                    scope=subject.scope,
                    limit=subject.limit,
                    count=count,
                    remaining=0,
                    backend="db",
                    degraded=degraded,
                    error=reason,
                )
            return RateLimitDecision(
                allowed=True,
                scope=subject.scope,
                limit=subject.limit,
                count=count,
                remaining=max(0, subject.limit - count),
                backend="db",
                degraded=degraded,
                error=reason,
            )
        return RateLimitDecision(
            allowed=True,
            scope=active[0].scope,
            limit=active[0].limit,
            remaining=active[0].limit,
            backend="db",
            degraded=degraded,
            error=reason,
        )
