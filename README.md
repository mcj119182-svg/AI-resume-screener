# AI 简历智能筛选系统

[![CI](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/ci.yml/badge.svg)](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/ci.yml)
[![Release](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/release.yml/badge.svg)](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/release.yml)

原仓库：<https://github.com/mcj119182-svg/AI-resume-screener>

把原来的 Python / Streamlit 单体项目渐进式升级为前后端分离的全栈系统：

```text
Vue 3 + Element Plus
        │  HTTP（X-API-Key，仅调用 Java）
        ▼
Java 17 + Spring Boot 3（业务后端，唯一业务库写入方）
        ├── MySQL 8.4（Flyway 版本化迁移）
        ├── Redis 0 号库（限流 Lua、分析缓存、JD 缓存）
        └── HTTP（X-Internal-Token）
                 ▼
        Python 3.13 + FastAPI（AI 服务）
                 ├── DeepSeek / OpenAI 兼容模型与 Function Calling
                 ├── Embedding API
                 └── Redis 0 号库（Embedding 缓存、HNSW 语义向量，前缀隔离）
```

Java 负责岗位、JD 版本、任务、查重、限流、历史、统计和事务；Python 只负责模型、Agent 工具循环、AI 输出校验与语义向量；Vue 不访问数据库或 Python 内部接口。根目录原有 Python / Streamlit 文件作为兼容层保留，不再参与新的 Compose 部署。

## 一、已实现功能

- **多岗位与不可变 JD 版本**：新增、编辑、查看、启用/停用岗位；每次标题或 JD 内容变化自动生成新版本，`job_description_versions` 保留历史原文。
- **同一简历投多个岗位**：精确查重、分析缓存、语义向量均包含 `job_id + jd_hash`；同一简历在不同岗位独立分析，不互相覆盖。
- **完整分析任务**：`analysis_tasks` 记录 `PENDING → PROCESSING → SUCCESS / FAILED`、缓存命中、精确复用、失败原因和起止时间；AI 失败不会被标为成功。
- **Java 业务后端**：Spring Boot 3、MyBatis-Plus、Spring Validation、Spring Security 共享 API Key、统一返回与异常、Swagger/OpenAPI、UTF-8。
- **限流与降级**：保留 Redis Lua 原子滑动窗口（按候选人 + 岗位），AI 失败释放名额；Redis 异常时按配置降级为 MySQL 时间窗口计数或放行。
- **查重与缓存**：Java 执行 SHA-256 规范化指纹精确查重、同岗位同 JD 版本高分复用、隔离分析缓存；缓存 Key 含简历哈希、岗位、JD 哈希、模型与 Prompt 版本。
- **Python AI 服务**：保留真实 Function Calling 工具循环、白名单、参数校验、最多轮数、提示注入防护、结构化校验；仅保留 `extract_skills` 工具，模型不能查询或修改业务库。
- **语义查重**：保留 Embedding 缓存、Redis Search/HNSW 与 shadow/enforce/off 模式；向量 Key 与检索过滤包含岗位和 JD 哈希；Embedding 或 Search 不可用时自动跳过语义查重，不影响主流程。
- **候选人历史**：数据库分页、姓名/技能/岗位/JD 版本/分数/时间筛选、排序、详情、归档（逻辑删除）、CSV 导出（防公式注入）。
- **Vue 管理端**：Dashboard、简历筛选（文本或 TXT/MD 上传）、岗位与版本抽屉、历史记录、候选人详情、任务管理。
- **部署**：五服务 Docker Compose、持久卷、健康检查、内部网络、Nginx 反向代理、日志轮转、非 root 运行。

## 二、目录结构与旧版兼容层

### 新架构目录

```text
backend-java/            Spring Boot 业务后端、H2 集成测试、Dockerfile
python-ai/               独立 FastAPI AI 服务、测试、Dockerfile
frontend/                Vue 3 + Vite + TypeScript + Element Plus、Nginx
database/
  migrations/            Flyway V1 旧基线、V2 多岗位与任务增量迁移
  schema.sql             全量结构参考（使用 Flyway 时不需要手工执行）
docker-compose.yml       五服务编排（新架构默认）
docker-compose.legacy.yml 旧版四服务编排备份（仅旧版兼容，不要与新版同时运行）
.env.example             环境变量模板（不含真实密钥）
.github/workflows/       CI（三服务测试 + 旧版回归 + 镜像构建）与 Release（三镜像）
```

### 旧版兼容文件（全部保留，未删除）

根目录原有 Python / Streamlit 文件以原项目为准保留，未覆盖、未删除：

```text
ai_screener.py           旧版 FastAPI 与筛选主流程
web_ui.py                旧版 Streamlit 页面
settings.py / cache.py / embeddings.py / rate_limiter.py / redis_client.py
semantic_dedup.py / vector_store.py / recruit_db_helper.py / metrics.py
tests/ / test_agent.py / p1_fix_test.py / scripts/ / resumes/ / benchmarks/
schema.sql               旧版根目录建表脚本（仅供旧版初始化）
migration_v3.sql         旧版增量迁移脚本
Dockerfile               旧版根镜像（旧版 Compose 使用）
requirements.txt / requirements-dev.txt  旧版依赖
```

新旧关系：

- 新架构（`backend-java` + `python-ai` + `frontend`）由 Java 独占业务库写入，旧版文件不再参与新的 `docker-compose.yml` 部署。
- 旧版兼容层直接访问 MySQL 的旧逻辑仍保留在根目录 Python 文件中，仅用于历史兼容与回退；**不要同时运行新旧两套服务写同一个业务库**。
- 旧版 Compose 已备份为 `docker-compose.legacy.yml`（仅旧版兼容，默认 `docker compose` 不读取）；新架构请使用根目录 `docker-compose.yml`。
- 新数据库结构以 `database/migrations/`（Flyway V1/V2）和 `database/schema.sql` 为准；根目录旧 `schema.sql`、`migration_v3.sql` 保留给旧版兼容层。

### 旧版本地启动（兼容层，可选）

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env             # 已有旧版 .env 则保留，不要覆盖真实密钥
mysql -u root -p < schema.sql    # 或 python ai_screener.py --migrate

uvicorn ai_screener:app --reload --port 8000
streamlit run web_ui.py
```

旧版 API 文档：<http://127.0.0.1:8000/docs>；旧版页面：<http://localhost:8501>。旧版四服务 Compose 可用 `docker compose -f docker-compose.legacy.yml up -d --build`（仅旧版兼容，不要与新版五服务同时运行）。

旧版测试：

```bash
pytest -m "not integration and not perf"
pytest -m integration
```

## 三、Docker Compose 一键部署

1. 安装 Docker 与 Docker Compose v2。
2. 准备环境变量（不要提交 `.env`）。新部署复制模板；如果原项目已有旧版 `.env`，**保留原文件**并按 `.env.example` 补充新变量：

```bash
cp .env.example .env
```

至少修改：`API_KEY`（模型密钥）、`API_AUTH_TOKEN`、`INTERNAL_API_TOKEN`、`DB_PASSWORD`、`DB_ROOT_PASSWORD`、`EMBEDDING_API_KEY`（可选）。真实部署保持 `AI_MOCK_MODE=false`、`APP_ENV=production`。

从旧版 `.env` 升级时，新架构至少需要补充：`API_AUTH_TOKEN`、`INTERNAL_API_TOKEN`、`REDIS_HOST`、`REDIS_PORT`、`JAVA_HOST_PORT`、`FRONTEND_PORT`、`CORS_ALLOWED_ORIGINS`、`PROMPT_VERSION`、`DEDUP_DAYS`、`DEDUP_SCORE`、`MIN_RESUME_CHARS` 等；旧版已有变量（模型、数据库、Redis、Embedding、限流、语义阈值）可继续沿用。新 `docker-compose.yml` 已把 Python AI 的语义索引名/前缀固定为 `scr:ai:idx:resume_vec_v2` / `scr:ai:vec:v2:`，不会读取旧 `.env` 中的旧索引名；如果本地直接启动 `python-ai` 服务，请将其设为 v2 值。

3. 构建并启动：

```bash
docker compose up -d --build
docker compose ps
```

默认入口：

- 前端：<http://localhost:8088>
- Java Swagger：<http://localhost:8080/swagger-ui.html>
- Java 健康检查：<http://localhost:8080/api/health>
- MySQL：仅本机 `127.0.0.1:3307`；Redis：仅本机 `127.0.0.1:6380`
- Python AI 仅在内部网络暴露 8001，不映射到宿主机

首次启动 Java 时 Flyway 自动执行 `database/migrations`。MySQL 与 Redis 数据分别持久化到 `mysql_data`、`redis_data`。前端在构建时写入 `API_AUTH_TOKEN` 作为请求头，因此修改令牌后需 `docker compose up -d --build frontend`。

**无模型密钥的本地演示**：可临时设置 `AI_MOCK_MODE=true` 且保持 `APP_ENV=development`。mock 返回确定性关键词匹配结果，仅用于联调，不代表真实模型质量；生产环境会拒绝以 mock 模式启动。

停止但保留数据：`docker compose down`。仅在确认不再需要数据时使用 `docker compose down -v`（会删除数据卷）。

## 四、本地开发

### 1. 基础设施

```bash
docker compose up -d mysql redis
```

此时本机映射为 MySQL `3307`、Redis `6380`。Java 本地运行需设置 `DB_PORT=3307`、`REDIS_PORT=6380`；Python 本地运行需设置 `REDIS_URL=redis://127.0.0.1:6380/0`。

### 2. Python AI 服务（端口 8001）

```bash
cd python-ai
python -m pip install -r requirements-dev.txt
export INTERNAL_API_TOKEN=dev-internal-token-change-me
export API_KEY=你的模型密钥
export REDIS_URL=redis://127.0.0.1:6380/0
export EMBEDDING_PROVIDER=auto
uvicorn app.main:app --host 127.0.0.1 --port 8001
```

未配置模型密钥时，可加 `AI_MOCK_MODE=true` 本地联调。Windows 终端请使用对应环境变量设置语法（`$env:变量名="值"`）。Python 不需要且不包含 MySQL 配置。

### 3. Java 业务后端（端口 8080）

```bash
cd backend-java
DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=recruiter DB_PASSWORD=你的密码 DB_NAME=recruit_db \
REDIS_HOST=127.0.0.1 REDIS_PORT=6380 PYTHON_AI_URL=http://127.0.0.1:8001 \
INTERNAL_API_TOKEN=dev-internal-token-change-me API_AUTH_TOKEN=dev-api-key-change-me \
mvn spring-boot:run
```

Java 启动时会自动执行 Flyway 迁移，不需要手工建表。

### 4. Vue 前端（端口 5173）

```bash
cd frontend
npm install
# 可选：新建 frontend/.env.local，内容 VITE_API_KEY=dev-api-key-change-me
npm run dev
```

Vite 将 `/api` 代理到 `http://localhost:8080`（可用 `VITE_PROXY_TARGET` 调整）。

## 五、核心接口

所有业务接口前缀 `/api`，除 `/api/health` 外要求请求头 `X-API-Key`。统一返回 `{ code, message, data, traceId }`，`code=0` 表示成功。

| 模块 | 接口 |
|---|---|
| 岗位 | `GET/POST /api/jobs`、`GET/PUT/DELETE /api/jobs/{id}`、`PUT /api/jobs/{id}/status`、`GET /api/jobs/active`、`GET /api/jobs/{id}/versions`、`GET /api/jobs/{id}/versions/{version}` |
| 简历筛选 | `POST /api/resumes/screen`（JSON）、`POST /api/resumes/screen/upload`（multipart：`file`、`jobId`、可选 `candidateName`） |
| 候选人 | `GET /api/candidates`、`GET/DELETE /api/candidates/{id}`、`GET /api/candidates/export` |
| 任务 | `GET /api/tasks`、`GET /api/tasks/{taskId}` |
| 系统 | `GET /api/dashboard/stats`、`GET /api/health` |

Python 内部接口：`POST /internal/ai/analyze`（必须携带 `X-Internal-Token`），`GET /health`。Java 连接超时默认 3 秒、读取超时 120 秒；Python 异常只记录日志并转为通用错误，不把内部堆栈返回前端。

筛选文件限制：**仅 UTF-8 编码的 TXT、MD，单文件 ≤ 2MB，简历 ≤ 8000 字符**；不保存原始文件，只保存安全文件名来源标记。当前没有实现 PDF/DOCX 解析。

## 六、数据库与迁移

- `job_descriptions`：岗位当前版本。
- `job_description_versions`：不可变版本历史（唯一键 `job_id + version`），保存每次变更时的标题、JD 原文与哈希。
- `candidates`：保留原表与旧字段语义，新增 `task_id`、`job_id`、`job_version`、`jd_version_id`、`job_title_snapshot`、`jd_hash`、`match_reasons`、`risk_items`、`status`、`archived`；`skills` 扩为 1000，`ai_review` 扩为 2000。新记录通过 `jd_version_id` 精确关联版本主键，并同时保留 `job_version`、岗位名称与 `jd_hash` 快照。
- `rejected_logs`：保留原字段，新增任务/岗位/JD 版本关联。
- `analysis_tasks`：任务生命周期、结果 ID、错误、缓存/重复标记。

**旧数据兼容**：旧候选人记录无法可靠推断当时岗位，新字段保持 `NULL`，前端标注“历史未记录岗位”，不伪造回填。`V2` 迁移使用“列不存在才添加”的存储过程，保留旧数据与旧 Hash。`V1` 使用 `IF NOT EXISTS`，`V2` 为增量升级。

**执行迁移前先备份**：

```bash
mysqldump -h 127.0.0.1 -P 3307 -u root -p --single-transaction --routines --triggers recruit_db > backup_before_v2.sql
```

**回滚方案**：迁移均为向后兼容的加列/加表/扩字段，不删除旧列。应用异常时先停止写入、恢复备份或回退上一版应用镜像；`job_description_versions` 与 `analysis_tasks` 不应自动删除，以免破坏审计。V2 没有自动 down 脚本，避免误删业务数据。

## 七、Redis Key 与数据归属

| 归属 | Key 示例 | 用途 / TTL |
|---|---|---|
| Java | `scr:java:rate:candidate_job:{nameHash32}:{jobId}` | Lua ZSET 滑动窗口，窗口时长 + 少量余量 |
| Java | `scr:java:analysis:v2:{resumeHash}:{jobId}:{jdHash}:{model}:{promptVersion}` | 成功分析缓存，默认 3600 秒；只写成功结果 |
| Java | `scr:java:jd:current:{jobId}` | 启用岗位 JD 缓存，默认 3600 秒，岗位修改/停用主动失效 |
| Python | `scr:ai-v2:embedding:{provider}:{model}:{dim}:{textVersion}:{textHash}` | Embedding 缓存，默认 7 天 |
| Python | `scr:ai:vec:v2:{jobId}:{jdHash}:{resumeHash}` | HNSW 向量 Hash，默认 90 天；索引名 `scr:ai:idx:resume_vec_v2` |

Java 与 Python 均使用 Redis db0（Redis Search 不支持在其他 db 创建索引），通过 `scr:java:*`、`scr:ai*` 前缀和独立 Key 类型严格隔离。Redis 不可用时 Java 限流按 `RATE_LIMIT_ON_REDIS_ERROR` 降级/放行，缓存回源数据库；Python 语义查重自动关闭，主分析流程继续。

## 八、测试与验证

```bash
# Python AI：13 项测试 + Ruff
cd python-ai
python -m pytest tests -q
python -m ruff check . --no-cache

# Java：7 项测试（H2 MySQL 模式完整 REST 流程 + 限流/CSV 单元测试）
cd backend-java
mvn test

# 前端：3 项测试 + 类型检查 + 生产构建
cd frontend
npm run test
npm run build

# 旧版兼容层回归（需要旧版依赖与 MySQL/Redis，新功能不依赖）
# 部分限流测试需要 fakeredis 的 Lua 运行时（lupa）；CI 通过 requirements-dev.txt 安装
python -m pytest tests -q
```

Java 测试重点覆盖：同简历两岗位独立分析、精确重复复用、JD 改版后不命中旧重复结果/旧缓存、历史详情读取旧 JD 原文、候选人 `jd_version_id` 关联、停用岗位不破坏历史、拒绝/语义跳过/AI 失败的任务状态、提示词注入拒绝、TXT 上传与路径处理、归档、分页筛选、统计、CSV 防注入、Lua 脚本调用与 Redis 故障降级。

**真实运行验证**（独立于 H2 自动化测试）：

- 真实 MySQL 8.4 + Redis 8.4 + Python FastAPI + Java 17 + Nginx 已跑通：认证、健康检查、两岗位同简历独立分析、同岗同 JD 精确复用、JD 从 V1 改到 V2 后独立分析且旧详情仍读 V1 原文、低分缓存命中、Redis Lua 限流第 6 次返回 429、停用岗位返回 409 且历史完整、同岗位语义重复返回 SKIPPED、Dashboard 统计、CSV 导出（UTF-8 无 BOM）。
- 真实旧库升级：从仅执行过 V1 且含旧候选人数据的 MySQL 库启动 Java，Flyway 依次执行基线、V1、V2；旧候选人保留且岗位/JD 字段保持 `NULL`，新分析正常写入并关联 `jd_version_id`。
- Redis Search 向量索引真实创建于 db0，向量 Key 与查询过滤按岗位、JD 哈希隔离；Redis 同时存在 `scr:java:*` 与 `scr:ai*` 两类 Key。
- 浏览器入口：通过 Nginx 访问 Vue 生产构建，六个页面路由、SPA 回退、静态资源缓存、`/api` 反向代理、UTF-8 响应头与 2MB 上传限制均已验证；并在浏览器中实际完成岗位选择、简历填写、提交和结果展示。
- Compose 整栈：五个服务在独立项目中全部达到 healthy，前端 → Nginx → Java → Python → Redis/MySQL 链路、Flyway 自动迁移、Python 无宿主机端口均已验证。该次整栈验证使用本地已编译产物组装的临时运行时镜像，不是从 Dockerfile 全量从零构建。

> 验证边界：
> - 本次真实联调使用 `AI_MOCK_MODE=true` 与 fake Embedding，仅验证链路、状态与隔离逻辑，不代表真实模型/Embedding 质量；真实 DeepSeek 与 Embedding 效果需配置有效密钥后验证。
> - 语义查重需要带 Search 模块的 Redis 8 / Redis Stack，普通 Redis 会自动关闭语义查重。
> - 完整 `docker compose up -d --build` 从零构建需要访问 Docker Hub、PyPI、Maven Central 与 npm 源；本机网络受限，完整镜像构建未在本机跑完，交由 GitHub Actions CI 的 `docker` job 和 Release 工作流构建三个服务镜像。

## 九、已知局限与安全说明

1. **认证是共享 API Key，不是多用户账号体系**：适合单团队内部部署；没有登录、JWT、角色权限。Vue 构建时携带 Key，浏览器端可见，公网部署应改为网关或服务端登录认证。
2. **同步分析**：当前同步等待 Java 调用 Python，没有 Kafka/RabbitMQ 异步队列；长任务依赖 HTTP 超时与任务状态查询，适合当前规模。
3. **文件格式**：只支持 UTF-8 TXT/MD；PDF/DOCX 需要额外解析与测试，未宣称支持。
4. **语义向量**：索引中的 `candidate_id` 在 AI 阶段为 0；查重条件使用岗位、JD 版本、姓名哈希、相似度、分数、时间与长度比例，不依赖业务库写入。
5. **默认密钥仅用于本地开发**：生产环境必须替换 `.env.example` 中所有 `change-me` 值，并修改 `INTERNAL_API_TOKEN`（Python 生产启动会检查默认值）。
6. 根目录旧版 `ai_screener.py`、`web_ui.py` 等文件保留用于历史兼容，仍属于旧架构，不应与新版同时对外写入同一业务库；旧版启动、测试与旧 Compose 备份见“二、目录结构与旧版兼容层”。
