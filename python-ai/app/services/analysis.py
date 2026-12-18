from __future__ import annotations

import logging
import re

from app.agents.resume_agent import NAME_PATTERN, ResumeAgent
from app.core.config import Settings
from app.schemas.ai import AnalyzeRequest, AnalyzeResponse
from app.services.model_client import ModelError
from app.services.semantic import SemanticDedup

logger = logging.getLogger(__name__)


class AnalysisFailed(RuntimeError):
    pass


class AnalysisService:
    def __init__(self, settings: Settings, agent: ResumeAgent, semantic: SemanticDedup) -> None:
        self.settings = settings
        self.agent = agent
        self.semantic = semantic

    def analyze(self, request: AnalyzeRequest) -> AnalyzeResponse:
        name = request.candidate_name.strip() or self._extract_name(request.resume_text)
        if self.settings.semantic_dedup_mode != "off":
            semantic = self.semantic.check(name, request.resume_text, request.resume_hash,
                                           request.job_id, request.jd_hash)
            if semantic.skipped:
                review = ("同一岗位、相同 JD 版本下存在语义高度相似的近期简历（相似度 %.2f，历史分数 %s 分），"
                          "本次未调用模型。" % (semantic.similarity, semantic.matched_score))
                return AnalyzeResponse(status="SKIPPED", name=name or "未知", skills=[],
                                       match_score=semantic.matched_score, ai_review=review[:2000],
                                       semantic_duplicate=True, similarity=semantic.similarity,
                                       matched_hash=semantic.matched_hash)
        try:
            analysis = self.agent.analyze(request)
        except ModelError as exc:
            logger.warning("AI 分析失败 requestId=%s：%s", request.request_id, exc)
            raise AnalysisFailed("AI 分析暂时失败") from exc

        candidate_name = analysis.name.strip() or name or "未知"
        skills = list(dict.fromkeys(item.strip()[:50] for item in analysis.skills if item.strip()))[:30]
        if analysis.match_score == 0 or not NAME_PATTERN.match(candidate_name):
            return AnalyzeResponse(status="REJECTED", name=candidate_name[:50], skills=skills,
                                   match_score=analysis.match_score, ai_review=analysis.ai_review[:2000],
                                   rejection_reason="zero_score" if analysis.match_score == 0 else "bad_name")
        response = AnalyzeResponse(
            status="SUCCESS", name=candidate_name[:50], skills=skills,
            match_score=analysis.match_score, ai_review=analysis.ai_review[:2000],
            match_reasons=[item[:500] for item in analysis.match_reasons[:8]],
            risk_items=[item[:500] for item in analysis.risk_items[:8]],
        )
        try:
            self.semantic.index(request.resume_hash, candidate_name, None, analysis.match_score,
                                request.resume_text, request.job_id, request.jd_hash)
        except Exception as exc:
            logger.warning("向量索引失败但分析结果仍有效：%s", type(exc).__name__)
        return response

    @staticmethod
    def _extract_name(text: str) -> str:
        for pattern in (r"(?:我叫|我是|姓名|名字)\s*[:：]?\s*([\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z·.\-]{0,19})",
                        r"^([\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z·.\-]{1,19})"):
            match = re.search(pattern, text, re.MULTILINE)
            if match and NAME_PATTERN.match(match.group(1).strip()):
                return match.group(1).strip()
        return ""
