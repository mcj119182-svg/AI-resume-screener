"""向量索引维护脚本。

用法：
    python scripts/reindex_vectors.py --recreate
    python scripts/reindex_vectors.py --from-dir resumes/
    python scripts/reindex_vectors.py --clear

说明：MySQL 不存简历原文，无法凭空重建历史向量；--from-dir 只对能提供
原始 txt 文件的简历生效，否则只能从升级后的新分析开始积累。
"""

from __future__ import annotations

import argparse
import os
import sys
from contextlib import closing

import pymysql

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ai_screener import resume_fingerprint  # noqa: E402
from recruit_db_helper import get_db_config  # noqa: E402
from redis_client import RedisClient  # noqa: E402
from semantic_dedup import build_semantic_dedup  # noqa: E402
from settings import get_settings  # noqa: E402


def recreate_index(settings) -> int:
    client = RedisClient(url=settings.redis_url)
    try:
        client.get().execute_command("FT.DROPINDEX", settings.semantic_index_name, "DD")
        print("已删除索引 %s" % settings.semantic_index_name)
    except Exception as exc:
        print("删除索引失败（可能本来就不存在）：%s" % exc)
    semantic = build_semantic_dedup(settings, client)
    ok = semantic.vector_store.ensure_index(force=True)
    print("索引重建：%s" % ("OK" if ok else "FAILED: %s" % semantic.vector_store._last_error))
    return 0 if ok else 1


def clear_vectors(settings) -> int:
    client = RedisClient(url=settings.redis_url)
    raw = client.get()
    if raw is None:
        print("Redis 未配置")
        return 1
    count = 0
    for key in raw.scan_iter(match=settings.semantic_index_prefix + "*", count=200):
        raw.delete(key)
        count += 1
    print("已删除 %d 个向量 key" % count)
    return 0


def reindex_dir(settings, directory: str) -> int:
    client = RedisClient(url=settings.redis_url)
    semantic = build_semantic_dedup(settings, client)
    if not semantic.enabled:
        print("语义查重未启用（检查 Redis/Embedding 配置）")
        return 1
    db = pymysql.connect(**get_db_config())
    indexed = 0
    try:
        with closing(db.cursor()) as cursor:
            for name in sorted(os.listdir(directory)):
                if not name.lower().endswith(".txt"):
                    continue
                path = os.path.join(directory, name)
                with open(path, "r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
                digest = resume_fingerprint(text)
                cursor.execute(
                    "SELECT id, name, match_score FROM candidates WHERE resume_hash=%s "
                    "ORDER BY id DESC LIMIT 1",
                    (digest,),
                )
                row = cursor.fetchone()
                if not row:
                    print("跳过 %s：MySQL 中没有对应的 resume_hash" % name)
                    continue
                ok = semantic.index(
                    resume_hash=digest,
                    name=row[1],
                    candidate_id=row[0],
                    match_score=int(row[2] or 0),
                    resume_text=text,
                )
                indexed += 1 if ok else 0
    finally:
        db.close()
    print("完成：索引 %d 份" % indexed)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recreate", action="store_true", help="删除并重建索引")
    parser.add_argument("--clear", action="store_true", help="删除所有向量 key")
    parser.add_argument("--from-dir", default="", help="从简历 txt 目录回填")
    args = parser.parse_args()
    settings = get_settings()
    if args.recreate:
        return recreate_index(settings)
    if args.clear:
        return clear_vectors(settings)
    if args.from_dir:
        return reindex_dir(settings, args.from_dir)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
