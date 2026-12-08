"""MySQL 连接入口。

所有连接参数都来自环境变量，代码里不再写死 host/user/db。
保留 `DB_CONFIG` 名称是为了兼容旧调用方；新代码请用 `get_db_config()`。
"""

from __future__ import annotations

import pymysql

from settings import get_settings


def get_db_config() -> dict:
    settings = get_settings()
    return {
        "host": settings.db_host,
        "port": settings.db_port,
        "user": settings.db_user,
        "password": settings.db_password or "",
        "database": settings.db_name,
        "charset": settings.db_charset,
        "connect_timeout": settings.db_connect_timeout,
        "read_timeout": 30,
        "write_timeout": 30,
        "autocommit": False,
    }


# 兼容旧代码/旧文档里的 DB_CONFIG
DB_CONFIG = get_db_config()


def get_recruit_connection():
    """获取数据库连接的统一入口。"""
    return pymysql.connect(**get_db_config())
