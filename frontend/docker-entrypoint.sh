#!/bin/sh
# 由 nginx 官方 entrypoint 在启动前 source，仅负责渲染配置。

# Key 只存在于容器环境变量中，不进入前端静态产物。
if [ -z "${API_AUTH_TOKEN:-}" ]; then
    echo "ERROR: API_AUTH_TOKEN 必须设置" >&2
    exit 1
fi

# 仅替换 ${API_AUTH_TOKEN}，$host 等 nginx 变量原样保留。
envsubst '${API_AUTH_TOKEN}' < /etc/nginx/app.conf.template > /etc/nginx/conf.d/default.conf
