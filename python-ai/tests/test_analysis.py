from app.core.config import Settings
from app.schemas.ai import AnalyzeRequest, ModelAnalysis
from app.services.analysis import AnalysisFailed, AnalysisService
from app.services.semantic import SemanticResult


class StubAgent:
    def __init__(self, result=None, error=None):
        self.result, self.error = result, error

    def analyze(self, request):
        if self.error:
            raise self.error
        return self.result


class StubSemantic:
    def __init__(self, result=None):
        self.result = result or SemanticResult(mode="enforce", reason="no_similar")
        self.checked = []
        self.indexed = []

    def check(self, *args):
        self.checked.append(args)
        return self.result

    def index(self, *args):
        self.indexed.append(args)
        return True


def request():
    return AnalyzeRequest(resume_text="姓名：张三\nPython 后端开发，熟悉 Redis 与 MySQL 数据库。",
                          jd_content="Python 后端工程师，熟悉 Redis。", job_id=3, job_version=4,
                          jd_hash="c" * 64, request_id="r-1", resume_hash="d" * 64, candidate_name="张三")


def test_success_is_indexed_with_job_scope():
    semantic = StubSemantic()
    agent = StubAgent(ModelAnalysis(name="张三", skills=["Python", "Redis"], match_score=86,
                                    ai_review="匹配", match_reasons=["技能吻合"], risk_items=["经验待确认"]))
    service = AnalysisService(Settings(semantic_dedup_mode="enforce"), agent, semantic)
    response = service.analyze(request())
    assert response.status == "SUCCESS" and response.match_reasons == ["技能吻合"]
    assert semantic.checked[0][3:] == (3, "c" * 64)
    assert semantic.indexed[0][-2:] == (3, "c" * 64)


def test_semantic_duplicate_skips_model():
    semantic = StubSemantic(SemanticResult(checked=True, skipped=True, would_skip=True, similarity=0.97,
                                           matched_hash="e" * 64, matched_score=90, reason="semantic_duplicate"))
    agent = StubAgent(error=AssertionError("模型不应被调用"))
    service = AnalysisService(Settings(semantic_dedup_mode="enforce"), agent, semantic)
    response = service.analyze(request())
    assert response.status == "SKIPPED" and response.semantic_duplicate and response.matched_hash == "e" * 64


def test_zero_score_is_rejected_not_saved_as_success():
    semantic = StubSemantic()
    agent = StubAgent(ModelAnalysis(name="张三", skills=[], match_score=0, ai_review="不像有效简历"))
    response = AnalysisService(Settings(semantic_dedup_mode="off"), agent, semantic).analyze(request())
    assert response.status == "REJECTED" and response.rejection_reason == "zero_score"
    assert semantic.indexed == []


def test_model_failure_never_returns_fake_success():
    from app.services.model_client import ModelError
    service = AnalysisService(Settings(semantic_dedup_mode="off"), StubAgent(error=ModelError("超时")), StubSemantic())
    try:
        service.analyze(request())
    except AnalysisFailed as exc:
        assert "暂时失败" in str(exc)
    else:
        raise AssertionError("应当抛出 AnalysisFailed")
