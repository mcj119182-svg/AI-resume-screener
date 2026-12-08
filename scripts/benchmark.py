"""本地/CI 性能采样脚本（真实服务，不伪造数据）。

用法：
    TEST_REDIS_URL=redis://127.0.0.1:6379/0 \
    TEST_MYSQL_HOST=127.0.0.1 TEST_MYSQL_USER=root TEST_MYSQL_PASSWORD=root \
    TEST_MYSQL_DB=recruit_test \
    python scripts/benchmark.py --iterations 500 --out benchmarks/results/local.json

说明：
* old_rate_limit 复刻旧实现：每次请求新建 MySQL 连接，再对 candidates /
  rejected_logs 各做一次 COUNT(*)；
* new_rate_limit 使用 Redis Lua 滑动窗口；
* cache_hit 测量 Redis GET 命中延迟；
* concurrency 用 30 线程同时抢 2 个名额，验证原子性。
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pymysql
import redis

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cache import Cache  # noqa: E402
from rate_limiter import RateLimiter, RateLimitSubject  # noqa: E402
from redis_client import RedisClient  # noqa: E402
from settings import Settings  # noqa: E402


def env(name, default=""):
    return os.getenv(name, default)


def mysql_config():
    return {
        "host": env("TEST_MYSQL_HOST", "127.0.0.1"),
        "port": int(env("TEST_MYSQL_PORT", "3306")),
        "user": env("TEST_MYSQL_USER", "root"),
        "password": env("TEST_MYSQL_PASSWORD", "root"),
        "database": env("TEST_MYSQL_DB", "recruit_test"),
        "charset": "utf8mb4",
        "connect_timeout": 5,
    }


def percentile(values, pct):
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(len(ordered) * pct) - 1))
    return ordered[index]


def summarize(values):
    return {
        "count": len(values),
        "p50_ms": round(statistics.median(values), 3),
        "p95_ms": round(percentile(values, 0.95), 3),
        "mean_ms": round(statistics.mean(values), 3),
    }


def old_rate_limit(iterations):
    cfg = mysql_config()
    cutoff = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 3600))
    samples = []
    for _ in range(iterations):
        start = time.perf_counter()
        conn = pymysql.connect(**cfg)
        try:
            with conn.cursor() as cursor:
                for table in ("candidates", "rejected_logs"):
                    cursor.execute(
                        "SELECT COUNT(*) FROM %s WHERE name = %%s AND create_time >= %%s" % table,
                        ("benchmark", cutoff),
                    )
                    cursor.fetchall()
        finally:
            conn.close()
        samples.append((time.perf_counter() - start) * 1000)
    return summarize(samples)


def new_rate_limit(iterations, redis_url):
    settings = Settings(
        redis_url=redis_url,
        rate_limit_backend="redis",
        cache_key_prefix="bench-" + uuid.uuid4().hex[:8],
        rate_limit_max_analyses=100000,
    )
    limiter = RateLimiter(RedisClient(url=redis_url), settings)
    subject = [RateLimitSubject("name", "benchmark", 100000)]
    samples = []
    for _ in range(iterations):
        start = time.perf_counter()
        limiter.acquire(subject)
        samples.append((time.perf_counter() - start) * 1000)
    return summarize(samples)


def cache_hit(iterations, redis_url):
    settings = Settings(redis_url=redis_url, cache_enabled=True,
                        cache_key_prefix="bench-" + uuid.uuid4().hex[:8])
    cache = Cache(RedisClient(url=redis_url), settings)
    key = cache.key("bench", "x")
    cache.set_json(key, {"ok": 1}, 60, "bench")
    samples = []
    for _ in range(iterations):
        start = time.perf_counter()
        cache.get_json(key, "bench")
        samples.append((time.perf_counter() - start) * 1000)
    return summarize(samples)


def concurrency(redis_url, workers=30):
    settings = Settings(
        redis_url=redis_url,
        rate_limit_backend="redis",
        cache_key_prefix="bench-" + uuid.uuid4().hex[:8],
        rate_limit_max_analyses=2,
    )
    limiter = RateLimiter(RedisClient(url=redis_url), settings)
    subject = [RateLimitSubject("name", "bench-concurrency", 2)]
    barrier = threading.Barrier(workers)

    def one():
        barrier.wait()
        return limiter.acquire(subject).allowed

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda _: one(), range(workers)))
    return {"workers": workers, "allowed": sum(1 for x in results if x), "expected": 2}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=500)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    redis_url = env("TEST_REDIS_URL", "")
    if not redis_url:
        raise SystemExit("请设置 TEST_REDIS_URL")

    raw = redis.Redis.from_url(redis_url, protocol=2, socket_connect_timeout=2)
    raw.ping()
    info = raw.info("server")

    mcfg = mysql_config()
    conn = pymysql.connect(**mcfg)
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT VERSION()")
            mysql_version = cursor.fetchone()[0]
    finally:
        conn.close()

    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "python": sys.version.split()[0],
        "redis_version": info.get("redis_version"),
        "mysql_version": mysql_version,
        "iterations": args.iterations,
        "old_rate_limit_mysql": old_rate_limit(args.iterations),
        "new_rate_limit_redis": new_rate_limit(args.iterations, redis_url),
        "cache_hit_redis": cache_hit(args.iterations, redis_url),
        "rate_limit_concurrency": concurrency(redis_url),
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)
    print(text)
    if args.out:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
        print("saved:", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
