# IntelliScreen 智能文档分析agent平台（AI招聘初筛场景)

[![CI](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/ci.yml/badge.svg)](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/ci.yml)
[![Release](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/release.yml/badge.svg)](https://github.com/mcj119182-svg/AI-resume-screener/actions/workflows/release.yml)

多岗位、不可变 JD 版本的简历初筛系统，前后端分离架构。

## 架构

```
浏览器
  │ HTTP（不带密钥）
  ▼
Vue 3 + Element Plus            :8088  管理端
  │ HTTP（Nginx 反向代理注入 X-API-Key）
  ▼
Java 17 · Spring Boot 3         :8080  业务后端，唯一业务库写入方
  ├── MySQL 8.4                 :3307  Flyway V1/V2 版本化迁移
  ├── Redis 8.4 (db0)           :6380  限流 Lua / 分析缓存 / JD 缓存
  │ HTTP · X-Internal-Token
  ▼
Python 3.13 · FastAPI           :8001  AI 服务，仅内部网络暴露
  ├── DeepSeek / OpenAI 兼容 · Function Calling
  ├── Embedding API
  └── Redis 8.4 (db0)                 Embedding 缓存 / HNSW 向量（前缀隔离）
```

职责边界：Java 负责岗位、JD 版本、任务、查重、限流、历史、统计与事务；Python 只做模型、Agent 工具循环、AI 输出校验与语义向量；Vue 不直接访问数据库或 Python 内部接口。

**认证密钥不下发浏览器**：前端代码与静态产物均不含 API Key。生产环境由 Nginx 在反向代理时用容器环境变量 `API_AUTH_TOKEN` 注入 `X-API-Key`（`frontend/nginx.conf` + `frontend/docker-entrypoint.sh`，启动时 envsubst 渲染），本地开发由 Vite 代理在 Node 侧注入（`frontend/vite.config.ts`）。

## 功能特性

- **多岗位 + 不可变 JD 版本**：标题或内容变更自动生成新版本，`job_description_versions` 保留历史原文。
- **同简历投多岗位**：精确查重、分析缓存、语义向量均以 `job_id + jd_hash` 隔离，互不覆盖。
- **任务生命周期**：`analysis_tasks` 记录 `PENDING → PROCESSING → SUCCESS / FAILED`，含缓存命中、重复标记、失败原因与起止时间；AI 失败不会标为成功。
- **精确查重与缓存**：Java 做 SHA-256 规范化指纹查重、同岗位同 JD 高分复用；缓存 Key 含简历哈希、岗位、JD 哈希、模型与 Prompt 版本。
- **限流与降级**：Redis Lua 原子滑动窗口（按候选人 + 岗位），AI 失败释放名额；Redis 异常时按配置降级为 MySQL 计数或放行。
- **AI Agent**：真实 Function Calling 循环，白名单仅 `extract_skills`，参数校验 + 提示注入防护 + 结构化 Schema 校验 + 最大轮数限制；模型无法访问业务库。
- **语义查重**：Embedding 缓存 + Redis Search/HNSW，支持 shadow / enforce / off；Embedding 或 Search 不可用时自动跳过，不影响主流程。
- **候选人历史**：分页、多维筛选、排序、详情、归档（逻辑删除）、CSV 导出（防公式注入）。
- **Vue 管理端**：Dashboard、简历筛选（文本 / TXT·MD 上传）、岗位与版本、历史、详情、任务管理六个页面。

## 快速开始

### Docker Compose（推荐）

```bash
cp .env.example .env
# 至少修改：API_KEY、API_AUTH_TOKEN、INTERNAL_API_TOKEN、
#          DB_PASSWORD、DB_ROOT_PASSWORD
docker compose up -d --build
docker compose ps
```

| 入口 | 地址 |
|---|---|
| 前端 | http://localhost:8088 |
| Java Swagger | http://localhost:8080/swagger-ui.html |
| Java 健康检查 | http://localhost:8080/api/health |
| MySQL / Redis | 仅 `127.0.0.1:3307` / `127.0.0.1:6380` |

Python AI 只在内部网络暴露 8001，不映射宿主机。首次启动 Java 时 Flyway 自动执行 `database/migrations`；数据持久化到 `mysql_data`、`redis_data` 卷。

前端 API Key 是**运行时**由 Nginx 从容器环境变量注入的，改 `API_AUTH_TOKEN` 后只需 `docker compose up -d frontend` 重启前端容器即可，**无需重新构建镜像**。停止保留数据用 `docker compose down`；`down -v` 会删除数据卷，谨慎使用。

> **无模型密钥的本地演示**：设 `AI_MOCK_MODE=true` 且 `APP_ENV=development`。mock 为确定性关键词匹配，仅用于联调；生产环境会拒绝以 mock 模式启动。

### 本地开发

先起基础设施（本机映射 MySQL `3307`、Redis `6380`）：

```bash
docker compose up -d mysql redis
```

三个服务分别启动：

```bash
# Python AI（:8001）
cd python-ai
pip install -r requirements-dev.txt
export INTERNAL_API_TOKEN=dev-internal-token-change-me
export API_KEY=你的模型密钥
export REDIS_URL=redis://127.0.0.1:6380/0
uvicorn app.main:app --host 127.0.0.1 --port 8001

# Java 业务后端（:8080，自动执行 Flyway）
cd backend-java
DB_HOST=127.0.0.1 DB_PORT=3307 DB_USER=recruiter DB_PASSWORD=你的密码 DB_NAME=recruit_db \
REDIS_HOST=127.0.0.1 REDIS_PORT=6380 PYTHON_AI_URL=http://127.0.0.1:8001 \
INTERNAL_API_TOKEN=dev-internal-token-change-me API_AUTH_TOKEN=dev-api-key-change-me \
mvn spring-boot:run

# Vue 前端（:5173）
cd frontend
npm install
# 可选：frontend/.env.local 写 API_AUTH_TOKEN=dev-api-key-change-me（需与 Java 一致）
npm run dev
```

Vite 把 `/api` 代理到 `http://localhost:8080`（`VITE_PROXY_TARGET` 可调整），并在 Node 侧注入 `X-API-Key`；前端源码不持有密钥。

Compose 已将 Python 语义索引名/前缀固定为 `scr:ai:idx:resume_vec_v2` / `scr:ai:vec:v2:`，本地直接启动 Python 服务时需手动设为 v2 值。

## 目录结构

```
backend-java/     Spring Boot 业务后端、H2 集成测试、Dockerfile
python-ai/        独立 FastAPI AI 服务、测试、Dockerfile
frontend/         Vue 3 + Vite + TS + Element Plus、Nginx
  nginx.conf            Nginx 配置模板（服务端注入 X-API-Key）
  docker-entrypoint.sh  启动时用 envsubst 渲染配置
  tests/api-key.test.ts 防止密钥回到浏览器侧的回归测试
database/
  migrations/     Flyway V1 基线 + V2 多岗位与任务增量
  schema.sql      全量结构参考（用 Flyway 时无需手工执行）
docker-compose.yml   五服务编排
.env.example         环境变量模板
.github/workflows/   CI + Release
```

## API 接口

业务接口前缀 `/api`，除 `/api/health` 外需请求头 `X-API-Key`（生产由 Nginx 注入，调用方无需自行携带）；统一返回 `{ code, message, data, traceId }`，`code=0` 为成功。

| 模块 | 接口 |
|---|---|
| 岗位 | `GET/POST /api/jobs`、`GET /api/jobs/active`、`GET/PUT/DELETE /api/jobs/{id}`、`PUT /api/jobs/{id}/status`、`GET /api/jobs/{id}/versions`、`GET /api/jobs/{id}/versions/{version}` |
| 简历筛选 | `POST /api/resumes/screen`（JSON）、`POST /api/resumes/screen/upload`（multipart：`file`、`jobId`、可选 `candidateName`） |
| 候选人 | `GET /api/candidates`、`GET/DELETE /api/candidates/{id}`、`GET /api/candidates/export` |
| 任务 | `GET /api/tasks`、`GET /api/tasks/{taskId}` |
| 系统 | `GET /api/dashboard/stats`、`GET /api/health` |

Python 内部接口：`POST /internal/ai/analyze`（需 `X-Internal-Token`）、`GET /health`。Java 连接超时 3s、读取超时 120s；Python 异常只记日志并转通用错误，不回传内部堆栈。

文件限制：**仅 UTF-8 的 TXT / MD，单文件 ≤ 2MB，简历 ≤ 8000 字符**；不保存原始文件。暂不支持 PDF / DOCX。

## 数据库与迁移

| 表 | 说明 |
|---|---|
| `job_descriptions` | 岗位当前版本 + `jd_hash` |
| `job_description_versions` | 不可变版本历史，唯一键 `job_id + version` |
| `candidates` | `task_id`、`job_id`、`jd_version_id`、`jd_hash`、`match_reasons`、`risk_items`、`status`、`archived`；`skills`/`ai_review` 扩容 |
| `rejected_logs` | 任务/岗位/JD 版本关联与相似度 |
| `analysis_tasks` | 任务生命周期、结果 ID、错误、缓存/重复标记 |

V1 用 `IF NOT EXISTS`，V2 为增量升级（列不存在才添加），均为向后兼容的加列/加表/扩字段，不删旧列。新记录通过 `jd_version_id` 精确关联版本主键，并保留岗位名称与 `jd_hash` 快照。V2 无自动 down 脚本，避免误删业务数据。

迁移前先备份：

```bash
mysqldump -h 127.0.0.1 -P 3307 -u root -p --single-transaction --routines --triggers recruit_db > backup_before_v2.sql
```

## Redis Key 与归属

| 归属 | Key 示例 | 用途 / TTL |
|---|---|---|
| Java | `scr:java:rate:candidate_job:{nameHash32}:{jobId}` | Lua ZSET 滑动窗口 |
| Java | `scr:java:analysis:v2:{resumeHash}:{jobId}:{jdHash}:{model}:{promptVersion}` | 成功分析缓存，3600s |
| Java | `scr:java:jd:current:{jobId}` | 启用岗位 JD 缓存，3600s |
| Python | `scr:ai-v2:embedding:{provider}:{model}:{dim}:{textVersion}:{textHash}` | Embedding 缓存，7 天 |
| Python | `scr:ai:vec:v2:{jobId}:{jdHash}:{resumeHash}` | HNSW 向量，90 天；索引 `scr:ai:idx:resume_vec_v2` |

双方共用 db0（Redis Search 不支持其他 db 建索引），靠前缀与 Key 类型隔离。Redis 不可用时：Java 限流按 `RATE_LIMIT_ON_REDIS_ERROR` 降级/放行、缓存回源数据库；Python 语义查重自动关闭，主流程继续。

## 测试与 CI

```bash
cd python-ai && python -m pytest tests -q && python -m ruff check . --no-cache
cd backend-java && mvn test
cd frontend && npm run test && npm run build
```

CI（`.github/workflows/ci.yml`）含五个 job：`python-ai`（Ruff + Pytest）、`java-backend`（JUnit 5）、`frontend`（Vitest + 构建）、`legacy-python`（MySQL/Redis 集成回归）、`docker`（Compose 校验 + 三镜像构建）。Release 工作流构建并发布三个服务镜像。

## 已知限制

1. **认证是共享 API Key，非多用户账号体系**：Key 只存在于服务端（容器环境变量），不下发浏览器；没有登录、JWT、角色权限。适合单团队内部部署，公网部署应改为网关或服务端登录认证。
2. **同步分析**：无 Kafka/RabbitMQ 异步队列，长任务依赖 HTTP 超时与任务状态查询，适合当前规模。
3. **文件格式**：仅 UTF-8 TXT/MD，PDF/DOCX 需额外解析与测试。
4. **语义查重**：索引中 `candidate_id` 在 AI 阶段为 0；查重依赖岗位、JD 版本、姓名哈希、相似度、分数、时间与长度比例。需带 Search 模块的 Redis 8 / Redis Stack，否则自动关闭。
5. **默认密钥仅供本地开发**：生产必须替换所有 `change-me` 值，尤其 `INTERNAL_API_TOKEN`（Python 生产启动会检查默认值）与 `API_AUTH_TOKEN`。
