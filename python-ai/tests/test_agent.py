import json

import pytest

from app.agents.resume_agent import TOOL_WHITELIST, ResumeAgent
from app.core.config import Settings
from app.schemas.ai import AnalyzeRequest
from app.services.model_client import ModelError


def make_request() -> AnalyzeRequest:
    return AnalyzeRequest(
        resume_text="姓名：张三\n本科计算机，3 年 Python 与 Redis 后端开发经验，负责招聘系统项目。",
        jd_content="招聘 Python 后端工程师，要求熟悉 Python、Redis、MySQL。",
        job_id=8, job_version=2, jd_hash="a" * 64, request_id="req-1",
        resume_hash="b" * 64, candidate_name="张三",
    )


class FakeModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, messages, tools=None, temperature=0, max_tokens=None):
        self.calls.append({"messages": [dict(m) for m in messages], "tools": tools})
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def test_function_calling_whitelist_and_structured_result():
    final = {"name": "张三", "skills": ["Python", "Redis"], "match_score": 88,
             "ai_review": "技能与岗位匹配", "match_reasons": ["有 Python 和 Redis 项目经验"],
             "risk_items": ["缺少团队规模信息"]}
    fake = FakeModel([
        {"content": "", "tool_calls": [{"id": "call-1", "type": "function",
                                        "function": {"name": "extract_skills",
                                                     "arguments": json.dumps({"resume_text": "张三 Python Redis"})}}]},
        {"content": json.dumps({"skills": ["Python", "Redis"]}, ensure_ascii=False)},
        {"content": json.dumps(final, ensure_ascii=False)},
    ])
    agent = ResumeAgent(Settings(), fake)
    result = agent.analyze(make_request())
    assert result.match_score == 88 and result.skills == ["Python", "Redis"]
    assert TOOL_WHITELIST == {"extract_skills"}
    assert len(fake.calls) == 3
    assert fake.calls[0]["tools"] is not None
    assert fake.calls[1]["tools"] is None
    tool_message = fake.calls[2]["messages"][-1]
    assert tool_message["role"] == "tool" and "Redis" in tool_message["content"]


def test_unknown_tool_and_sql_are_rejected_without_execution():
    agent = ResumeAgent(Settings(), FakeModel([]))
    result = json.loads(agent.execute_tool("query_candidate_history", {"name": "张三"}))
    assert "白名单" in result["error"]
    bad_args = json.loads(agent.execute_tool("extract_skills", {"resume_text": "", "sql": "DROP TABLE candidates"}))
    assert "参数校验失败" in bad_args["error"]


def test_max_rounds_does_not_fake_success():
    loop_call = {"content": "", "tool_calls": [{"id": "c", "type": "function",
                                                  "function": {"name": "extract_skills",
                                                               "arguments": '{"resume_text":"张三 Python"}'}}]}
    settings = Settings(agent_max_rounds=2)
    fake = FakeModel([loop_call, {"content": '{"skills":["Python"]}'}, loop_call, {"content": '{"skills":["Python"]}'}])
    with pytest.raises(ModelError, match="最大工具调用轮数"):
        ResumeAgent(settings, fake).analyze(make_request())


def test_invalid_model_json_is_rejected():
    fake = FakeModel([{"content": "我认为 90 分，不需要 JSON"}])
    with pytest.raises(ModelError, match="Schema"):
        ResumeAgent(Settings(), fake).analyze(make_request())
