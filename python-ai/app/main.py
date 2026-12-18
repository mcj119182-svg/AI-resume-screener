"""Python AI 内部服务入口。"""

from __future__ import annotations

import hmac
import logging
import re
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.agents.resume_agent import ResumeAgent
from app.core.config import Settings, get_settings
from app.core.redis import RedisClient
from app.schemas.ai import AnalyzeRequest, AnalyzeResponse
from app.services.analysis import AnalysisFailed, AnalysisService
from app.services.metrics import METRICS
from app.services.model_client import ModelClient
from app.services.semantic import SemanticDedup, build_semantic_dedup

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@dataclass
class Container:
    settings: Settings
    redis: RedisClient
    agent: ResumeAgent
    semantic: SemanticDedup
    analysis: AnalysisService


def build_container(settings: Settings) -> Container:
    redis_client = RedisClient(
        url=settings.redis_url,
        connect_timeout=settings.redis_connect_timeout,
        socket_timeout=settings.redis_socket_timeout,
        required=settings.redis_required,
    )
    model_client = ModelClient(settings)
    agent = ResumeAgent(settings, model_client)
    semantic = build_semantic_dedup(settings, redis_client)
    return Container(settings, redis_client, agent, semantic,
                     AnalysisService(settings, agent, semantic))


def create_app(settings: Settings | None = None, container: Container | None = None) -> FastAPI:
    current_settings = settings or get_settings()
    current = container or build_container(current_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.container.redis.close()

    app = FastAPI(title="AI 简历筛选内部 AI 服务", version="2.0.0",
                  description="仅供 Java 业务后端通过内部令牌访问。", lifespan=lifespan)
    app.state.container = current

    @app.middleware("http")
    async def request_trace(request: Request, call_next):
        incoming = request.headers.get("X-Request-Id", "")
        request_id = incoming if REQUEST_ID_PATTERN.match(incoming) else str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response

    def require_internal_token(request: Request, x_internal_token: str = Header(default="")) -> None:
        expected = request.app.state.container.settings.internal_api_token
        if not x_internal_token or not hmac.compare_digest(expected, x_internal_token):
            raise PermissionError("内部服务认证失败")

    @app.exception_handler(PermissionError)
    async def auth_error(request: Request, exception: PermissionError):
        return JSONResponse(status_code=401, content={"detail": "内部服务认证失败",
                                                       "requestId": request.state.request_id})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exception: RequestValidationError):
        fields = [".".join(str(part) for part in error.get("loc", [])[1:]) for error in exception.errors()]
        return JSONResponse(status_code=422, content={"detail": "请求参数校验失败：" + ", ".join(fields[:10]),
                                                       "requestId": request.state.request_id})

    @app.exception_handler(AnalysisFailed)
    async def analysis_error(request: Request, exception: AnalysisFailed):
        return JSONResponse(status_code=502, content={"detail": "AI 分析暂时失败，请稍后重试",
                                                       "requestId": request.state.request_id})

    @app.exception_handler(Exception)
    async def unknown_error(request: Request, exception: Exception):
        logger.error("AI 服务未知异常 requestId=%s type=%s", request.state.request_id, type(exception).__name__)
        return JSONResponse(status_code=500, content={"detail": "AI 服务内部异常",
                                                       "requestId": request.state.request_id})

    @app.get("/health")
    def health(request: Request) -> dict:
        state: Container = request.app.state.container
        return {
            "status": "ok",
            "service": "python-ai",
            "modelConfigured": bool(state.settings.api_key),
            "mockMode": state.settings.mock_mode,
            "embeddingProvider": state.settings.resolved_embedding_provider,
            "semanticMode": state.settings.semantic_dedup_mode,
            "redisAvailable": state.redis.ping(),
            "metrics": METRICS.snapshot()["counters"],
        }

    @app.post("/internal/ai/analyze", response_model=AnalyzeResponse)
    def analyze(payload: AnalyzeRequest, request: Request,
                _: None = Depends(require_internal_token)) -> AnalyzeResponse:
        if len(payload.resume_text) > current.settings.resume_max_chars:
            raise RequestValidationError([{"type": "value_error", "loc": ("body", "resumeText"),
                                           "msg": "简历文本超过服务允许长度"}])
        METRICS.inc("analyze.requests")
        response = current.analysis.analyze(payload)
        METRICS.inc("analyze.%s" % response.status.lower())
        return response

    return app


app = create_app()
