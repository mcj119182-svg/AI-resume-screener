"""OpenAI 兼容的模型客户端，只负责一次对话调用与异常归一化。"""

from __future__ import annotations

import logging
from typing import Any

import requests

from app.core.config import Settings

logger = logging.getLogger(__name__)


class ModelError(RuntimeError):
    pass


class ModelClient:
    def __init__(self, settings: Settings, session=None) -> None:
        self.settings = settings
        self.session = session or requests.Session()

    def chat(self, messages: list[dict], tools: list[dict] | None = None,
             temperature: float = 0, max_tokens: int | None = None) -> dict:
        if not self.settings.api_key:
            raise ModelError("模型 API 密钥未配置")
        payload: dict[str, Any] = {
            "model": self.settings.model_name,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        try:
            response = self.session.post(
                self.settings.api_url,
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer %s" % self.settings.api_key},
                json=payload,
                timeout=(min(5, self.settings.request_timeout), self.settings.request_timeout),
            )
            response.raise_for_status()
            body = response.json()
            message = body["choices"][0]["message"]
            if not isinstance(message, dict):
                raise ModelError("模型响应消息格式异常")
            return message
        except ModelError:
            raise
        except requests.Timeout as exc:
            logger.warning("模型调用超时")
            raise ModelError("模型调用超时") from exc
        except requests.RequestException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            logger.warning("模型调用失败 HTTP=%s", status)
            raise ModelError("模型服务调用失败") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            logger.warning("模型响应结构异常：%s", type(exc).__name__)
            raise ModelError("模型响应结构异常") from exc
