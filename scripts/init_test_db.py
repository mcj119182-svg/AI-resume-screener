"""初始化测试数据库（只用于 CI / 本地集成测试）。

用法：
    TEST_MYSQL_HOST=127.0.0.1 TEST_MYSQL_USER=root TEST_MYSQL_PASSWORD=root \
    TEST_MYSQL_DB=recruit_test python scripts/init_test_db.py --reset

脚本会：
1. 创建测试库（不与业务库 recruit_db 混用）；
2. 读取 schema.sql，跳过 CREATE DATABASE / USE，执行建表；
3. 写入默认 JD。
"""

from __future__ import annotations

import argparse
import os
import re
import sys

import pymysql

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="先删除测试库")
    args = parser.parse_args()

    host = env("TEST_MYSQL_HOST", "127.0.0.1")
    port = int(env("TEST_MYSQL_PORT", "3306"))
    user = env("TEST_MYSQL_USER", "root")
    password = env("TEST_MYSQL_PASSWORD", "root")
    database = env("TEST_MYSQL_DB", "recruit_test")

    if database == "recruit_db":
        raise SystemExit("拒绝初始化业务库 recruit_db；请设置 TEST_MYSQL_DB=recruit_test")

    conn = pymysql.connect(host=host, port=port, user=user, password=password,
                           charset="utf8mb4", autocommit=True)
    try:
        with conn.cursor() as cursor:
            if args.reset:
                cursor.execute("DROP DATABASE IF EXISTS `%s`" % database)
            cursor.execute(
                "CREATE DATABASE IF NOT EXISTS `%s` DEFAULT CHARACTER SET utf8mb4 "
                "COLLATE utf8mb4_unicode_ci" % database
            )
    finally:
        conn.close()

    schema_path = os.path.join(ROOT, "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as handle:
        schema = handle.read()

    # 去掉建库/切库语句，改为在测试库执行
    schema = re.sub(r"CREATE DATABASE.*?;", "", schema, flags=re.S | re.I)
    schema = re.sub(r"USE\s+`?\w+`?\s*;", "", schema, flags=re.I)

    conn = pymysql.connect(host=host, port=port, user=user, password=password,
                           database=database, charset="utf8mb4",
                           client_flag=pymysql.constants.CLIENT.MULTI_STATEMENTS,
                           autocommit=True)
    try:
        with conn.cursor() as cursor:
            for statement in [s.strip() for s in schema.split(";") if s.strip()]:
                cursor.execute(statement)
                # 多语句模式下需要消费结果，避免 "Commands out of sync"
                while cursor.nextset():
                    pass
    finally:
        conn.close()

    print("测试库已初始化：%s@%s:%s/%s" % (user, host, port, database))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
