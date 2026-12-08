# AI 简历智能初筛系统（Redis 限流 / 语义查重 / 缓存 / CI）

[![CI](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/ci.yml/badge.svg)](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/ci.yml)
[![Release](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/release.yml/badge.svg)](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/release.yml)

> Python 3.13 · FastAPI · DeepSeek Function Calling · MySQL 8.4 · Redis 8 · Streamlit · Docker Compose · GitHub Actions

在原项目基础上增量升级，保留原有 Agent、工具白名单、SHA-256 查重、质量门槛、审计和状态码，新增：

- **Redis 分布式限流**：Lua 滑动窗口，按候选人姓名 / 用户 / 业务标识限流；
- **Embedding 语义查重**：Redis 8 Search 向量索引 + 可配置阈值，识别改写简历；
- **Redis 缓存**：分析结果、Embedding、岗位 JD，带 TTL 与版本化失效；
- **工程化**：pytest 单测/集成测试、Ruff、Dockerfile/Compose、GitHub Actions CI/CD。

---

## 1. 架构

```mermaid
flowchart TD
    UI["Streamlit web_ui.py"] -->|"直接调用（兼容旧路径）"| APP["ai_screener"]
    API["FastAPI /screen_resume"] --> APP
    APP --> PRE["precheck_resume"]
    PRE --> Q["质量门槛"]
    Q --> RL["Redis RateLimiter（Lua 原子滑动窗口）"]
    RL -->|"超限"| R429["429 too_many_requests"]
    RL --> SHA["SHA-256 精确查重（MySQL）"]
    SHA -->|"命中"| SKIP["200 skipped"]
    SHA --> CACHE["分析结果缓存（Redis）"]
    CACHE -->|"命中"| SAVE["写 MySQL"]
    CACHE --> SEM["语义查重：Embedding + Redis HNSW"]
    SEM -->|"相似度 ≥ 阈值"| SKIP2["200 skipped: semantic_duplicate"]
    SEM --> AGENT["DeepSeek Agent（Function Calling）"]
    AGENT --> VAL["validate_ai_payload"]
    VAL --> DB[("MySQL candidates / rejected_logs")]
    VAL --> CACHE2["回填缓存"]
    VAL --> VEC["写 Redis 向量（TTL）"]
    API --> HEALTH["/health：MySQL / Redis / 向量索引"]
    API --> STATS["/stats：缓存 / 限流 / 语义指标"]
```

存储职责：

| 存储 | 职责 |
|---|---|
| MySQL | 业务数据唯一来源：`candidates`、`rejected_logs`、`job_descriptions` |
| Redis | 限流计数、缓存、向量 ANN 索引（派生数据） |
| Embedding Provider | 通过 OpenAI 兼容 `/embeddings` 接口调用；DeepSeek 本身不提供 embeddings |

**不引入第二个向量数据库**。普通 Redis 没有 `FT.CREATE/FT.SEARCH`；本项目使用 Redis 8 内置 Search（或 Redis Stack），启动时用 `FT._LIST` 探测，缺少模块时语义查重自动降级。

---

## 2. 功能

### 2.1 原有功能保持不变

- 简历质量门槛：规范化后 <20 字、纯数字、乱码 → `invalid_resume`；
- 同名限流：1 小时内最多分析 2 次（规则保留，实现改为 Redis）；
- SHA-256 精确查重：同名 + 同指纹 + 3 天内 >80 分 → `skipped`；
- DeepSeek Function Calling：`query_candidate_history` / `extract_skills`，最多 5 轮；
- 输出校验：分数钳制、注入检测、字段截断；
- MySQL 落库与 `rejected_logs` 审计；
- 状态码：`ok / skipped / invalid_resume / too_many_requests / db_error / ai_error`。

### 2.2 Redis 限流

- Lua 脚本内完成“清理过期 + 计数 + 判断 + 写入 + 续期”，不是 `GET` + `INCR`；
- 维度：`name`（默认 2 次/小时）、`user`（`X-User-Id`）、`business`（`X-Business-Id`）；
- Key 只存哈希，不存姓名明文：`scr:v1:rl:{scope}:{sha256[:24]}`；
- Redis 不可用时按 `RATE_LIMIT_ON_REDIS_ERROR=db|open` 降级；默认回退原 MySQL 计数，并标注 `degraded`；
- 429 响应带 `X-RateLimit-*` 头。

### 2.3 Embedding 语义查重

- 只缓存/索引**新分析成功**的简历；MySQL 不存原文，历史数据无法自动补向量（见限制）；
- 语义文本规范化：NFKC、小写、合并空白、去联系方式，保留语义结构；
- Redis HNSW 索引字段：`name_hash`、`resume_hash`、`candidate_id`、`match_score`、`created_ts`、`text_length`、`embedding`；
- 默认判定：同姓名 + 余弦相似度 ≥ 0.92 + 历史 >80 分 + 3 天内 + 长度比例 0.6~1.8；
- `SEMANTIC_DEDUP_MODE=off|shadow|enforce`，可先 shadow 观察再 enforce；
- 返回 `similar_resumes`（相似度、分数、天数、hash 前缀）。

### 2.4 Redis 缓存

| 数据 | Key | TTL |
|---|---|---|
| 分析结果 | `scr:v1:analysis:{prompt_ver}:{model}:{jd_hash}:{resume_hash}` | 1h |
| Embedding | `scr:v1:emb:{provider}:{model}:{dim}:{version}:{text_hash}` | 7d |
| 岗位 JD | `scr:v1:jd:{job_id}:current` | 1h |
| 招聘向量 | `scr:v1:vec:{resume_hash}` | 90d |

不缓存简历原文、被拒结果、用户历史；缓存不绕过质量门槛和限流。

---

## 3. 快速开始

### 3.1 本地

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env             # 修改 DB_PASSWORD / API_KEY / WEB_PASSWORD
mysql -u root -p < schema.sql    # 或 python ai_screener.py --migrate

uvicorn ai_screener:app --reload --port 8000
streamlit run web_ui.py
```

- API 文档：http://127.0.0.1:8000/docs
- 页面：http://localhost:8501
- Redis 可选：不启动 Redis 时 `RATE_LIMIT_BACKEND=db` 回退旧逻辑；语义查重需要 Redis 8（带 Search）和 Embedding 配置。

### 3.2 Docker Compose

```bash
cp .env.example .env
# 至少修改 DB_PASSWORD / DB_ROOT_PASSWORD / WEB_PASSWORD
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
```

| 服务 | 端口（宿主） | 说明 |
|---|---|---|
| api | 8000 | FastAPI；`/health`、`/stats` |
| ui | 8501 | Streamlit |
| mysql | 3307 | MySQL 8.4；自动执行 `schema.sql` |
| redis | 6380 | Redis 8.4，内置 Search；AOF + `noeviction` |

> 宿主机 3307/6380 是为了避免与本机已有 MySQL/Redis 冲突，可在 `.env` 修改。

### 3.3 主要环境变量

完整列表见 [`.env.example`](.env.example)，关键项：

```dotenv
API_KEY=                         # DeepSeek Key，绝不提交
DB_HOST=127.0.0.1
DB_PASSWORD=change-me
REDIS_URL=redis://127.0.0.1:6379/0
RATE_LIMIT_BACKEND=redis
RATE_LIMIT_MAX_ANALYSES=2
RATE_LIMIT_WINDOW_MINUTES=60
CACHE_ENABLED=true
SEMANTIC_DEDUP_MODE=enforce
SEMANTIC_DEDUP_THRESHOLD=0.92
WEB_PASSWORD=change-me-web

# 千问 Embedding（阿里云百炼，OpenAI 兼容模式）
EMBEDDING_PROVIDER=openai_compatible
EMBEDDING_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_API_KEY=               # 填你的百炼 API Key；也支持 DASHSCOPE_API_KEY
EMBEDDING_MODEL=text-embedding-v4
EMBEDDING_DIM=1024
EMBEDDING_BATCH_SIZE=10          # text-embedding-v4/v3 单次最多 10 行
```

### 3.4 千问 Embedding 配置（后面填 Key 即可）

1. 在阿里云百炼控制台创建 API Key；
2. 把 Key 填到 `.env` 的 `EMBEDDING_API_KEY`（或 `DASHSCOPE_API_KEY`）；
3. 默认使用 `text-embedding-v4`、1024 维；模型也支持 2048/1536/768/512 等维度，但 **`EMBEDDING_DIM` 必须与模型输出维度、Redis 索引维度一致**；
4. 修改维度后执行：

```bash
python scripts/reindex_vectors.py --recreate
# 并清理旧 Embedding 缓存（或提升 CACHE_VERSION）
```

- 华北2（北京）建议使用百炼业务空间专属域名：
  `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`
- 旧域名 `https://dashscope.aliyuncs.com/compatible-mode/v1` 仍可用。
- 配置后可访问 `GET /health`，`checks.vector.enabled/search_module/index_ready` 应为 `true`。
- 官方接口说明：[OpenAI Embedding 接口兼容](https://help.aliyun.com/zh/model-studio/embedding-interfaces-compatible-with-openai)

> DeepSeek API 文档未提供 embeddings 接口；语义查重使用上面的千问 Embedding。`EMBEDDING_PROVIDER=fake` 仅用于测试，生产环境会自动禁用。

---

## 4. 数据库变更

`schema.sql` 已包含全新安装所需结构；旧库执行：

```bash
mysql -u root -p recruit_db < migration_v3.sql
# 或
python ai_screener.py --migrate
```

v3 变更：

- `rejected_logs.similarity DECIMAL(5,4)`、`matched_hash CHAR(64)` + 索引；
- 新表 `job_descriptions`（默认 JD 一行）；
- 原有 `candidates.resume_hash`、`rejected_logs` 保留。

---

## 5. 测试

```bash
# 全部
pytest

# 只跑单元 + 旧脚本回归
pytest -m "not integration and not perf"

# MySQL / Redis 集成（需要服务）
TEST_MYSQL_HOST=127.0.0.1 TEST_MYSQL_USER=root TEST_MYSQL_PASSWORD=root \
TEST_MYSQL_DB=recruit_test TEST_REDIS_URL=redis://127.0.0.1:6379/0 \
pytest -m integration

# 旧回归脚本（保留）
python test_agent.py
python p1_fix_test.py

# Ruff
ruff check .
```

### 已实际执行的结果（2026-12-08，Windows / Python 3.13.5）

| 项目 | 结果 |
|---|---|
| `python test_agent.py` | **162 项通过，0 失败** |
| `python p1_fix_test.py` | **ALL PASS** |
| `pytest -m "not perf"` | **53 passed，0 skipped**（Docker Redis 8.4.9 + MySQL） |
| MySQL 集成测试 | **4 passed**（本地 `recruit_test`，root/root） |
| Redis 集成测试 | **4 passed**（Docker Redis 8.4.9，含 `FT._LIST` / 向量索引 / 并发限流 / 缓存 TTL） |
| Ruff | **All checks passed** |
| Docker 镜像构建 | **成功**（`docker build`，本地 Python 3.13-slim 基础镜像） |
| Docker Compose | **四服务全部 healthy**：api / ui / mysql / redis；API `/health` 200、UI `/_stcore/health` 返回 ok；用 `EMBEDDING_PROVIDER=fake` 验证时 `/health.vector` 为 `enabled=true / search_module=true / index_ready=true`（仅链路验证，不代表语义质量） |
| GitHub Actions | 工作流已写入，**尚未推送，未声称已通过** |

### 真实性能采样（不是估算）

环境：Windows、Python 3.13.5、MySQL 8.4.11、Docker Redis **8.4.9**（官方镜像，含 Search），
300 次采样，结果文件：[`benchmarks/results/local-2026-12-08-docker-redis8.json`](benchmarks/results/local-2026-12-08-docker-redis8.json)。

| 指标 | 旧实现 | 新实现 |
|---|---:|---:|
| 限流 p50 | 21.855 ms（每次新建连接 + 2 次 MySQL COUNT） | **2.229 ms**（Redis Lua，经宿主端口映射） |
| 限流 p95 | 42.440 ms | **2.934 ms** |
| 缓存命中 p50 | — | **0.643 ms** |
| 30 并发抢 2 个名额 | — | **allowed=2 / expected=2** |

注意：这是本机微基准，Redis 通过 Docker 端口映射访问，包含网络/容器开销；**真实 Embedding 调用和端到端 LLM 延迟未测**。没有伪造任何数字。

额外端到端验证：同一姓名连续 3 次 `precheck_resume`（真实 Redis + MySQL），结果为 `ok / ok / too_many_requests`，第三次 `backend=redis`、`count=2`，说明 Redis 限流与 MySQL 查重链路已接通。


---

## 6. GitHub Actions / CI-CD

`.github/workflows/ci.yml`：

1. **Ruff lint**；
2. **Tests**：启动 MySQL 8.4 + Redis 8.4 service，先执行 `FT._LIST` 确认 Search 模块可用，初始化隔离的 `recruit_test`，跑单元/回归 + 集成测试；LLM 全部 mock，Embedding 用 fake，不依赖真实 API；
3. **Docker**：`docker build` + `docker compose config` 验证。

`.github/workflows/release.yml`：推送 `v*` tag 时构建并推送 GHCR 镜像（不自动部署服务器）。

安全：

- 仓库只提交 `.env.example`；`.env` 已在 `.gitignore`；
- CI 使用 dummy `API_KEY`，不读取真实 Secret；
- 测试库 `recruit_test` 与业务库隔离；
- 工作流失败会停在具体命名步骤，没有 `continue-on-error` / 跳过失败测试。

---

## 7. 项目结构

```text
.
├── ai_screener.py          # 预检、Agent、校验、入库、FastAPI、/health、/stats
├── settings.py             # 环境变量集中配置
├── redis_client.py         # Redis 连接、熔断、Search 探测
├── rate_limiter.py         # Lua 滑动窗口限流 + DB 降级
├── cache.py                # 分析/Embedding/JD 缓存
├── embeddings.py           # Embedding Provider 抽象
├── vector_store.py         # Redis 向量索引与 KNN
├── semantic_dedup.py       # 语义查重决策
├── metrics.py              # 轻量指标
├── web_ui.py               # Streamlit（补了 too_many_requests 分支）
├── recruit_db_helper.py    # MySQL 连接（全部环境变量）
├── schema.sql              # 全新建库
├── migration_v3.sql        # 旧库增量迁移
├── tests/                  # pytest 单测/集成/回归
├── scripts/init_test_db.py # 初始化隔离测试库
├── scripts/benchmark.py    # 真实 Redis/MySQL 微基准
├── scripts/reindex_vectors.py
├── benchmarks/results/     # 采样结果 JSON
├── Dockerfile
├── docker-compose.yml
├── .github/workflows/
└── .env.example
```

---

## 8. 已知限制

1. **语义查重需要 Embedding 服务**：DeepSeek 没有 embeddings 接口；不配置 provider 时语义能力关闭，SHA-256 仍正常。
2. **历史简历无法补向量**：MySQL 只存 `resume_hash`，不存原文；语义索引从升级后新分析开始积累。
3. **UI 仍直接 import 后端函数**：与旧行为一致；`X-User-Id` 维度限流只对 FastAPI 调用生效。README 不再声称 UI 经过 FastAPI。
4. **接口无鉴权**：`X-User-Id` 可伪造；生产需加 API 网关/鉴权。
5. **Redis 8 许可证**：RSALv2 / SSPLv1 / AGPLv3 三选一；商用前请确认合规。
6. **Docker 已在本机验证**：`docker build` 成功，Compose 四服务 healthy；GitHub Actions 仍需 push 后实际运行。
7. **性能数据范围有限**：本机用 Docker Redis 8.4.9 测了限流/缓存/并发，见上表；真实 Embedding 调用和端到端 LLM 延迟未测。`scripts/benchmark.py` 可复跑，不虚构数字。

---

## 9. 安全

- 所有密钥/密码走环境变量或 `.env`，不写入源码；
- `rejected_logs` 只记录必要字段，不存简历原文；
- Redis 向量索引只存 `name_hash`，不存姓名明文；
- 日志不打印完整简历/密钥；
- 生产建议：Redis ACL/密码/TLS、MySQL 最小权限账号、API 鉴权、HTTPS、备份。
