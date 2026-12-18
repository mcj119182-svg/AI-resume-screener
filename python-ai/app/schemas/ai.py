from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(item.capitalize() for item in rest)


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class AnalyzeRequest(CamelModel):
    resume_text: str = Field(min_length=1, max_length=20000)
    jd_content: str = Field(min_length=1, max_length=30000)
    job_id: int = Field(gt=0)
    job_version: int = Field(gt=0)
    jd_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    request_id: str = Field(min_length=1, max_length=64)
    resume_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_name: str = Field(default="", max_length=50)


class AnalyzeResponse(CamelModel):
    status: Literal["SUCCESS", "REJECTED", "SKIPPED"]
    name: str = Field(default="未知", max_length=50)
    skills: list[str] = Field(default_factory=list)
    match_score: int | None = Field(default=None, ge=0, le=100)
    ai_review: str = Field(default="", max_length=2000)
    match_reasons: list[str] = Field(default_factory=list)
    risk_items: list[str] = Field(default_factory=list)
    semantic_duplicate: bool = False
    similarity: float | None = Field(default=None, ge=-1, le=1)
    matched_hash: str | None = None
    rejection_reason: str | None = None


class ModelAnalysis(BaseModel):
    name: str = Field(default="未知", max_length=50)
    skills: list[str] = Field(default_factory=list)
    match_score: int = Field(ge=0, le=100)
    ai_review: str = Field(default="", max_length=2000)
    match_reasons: list[str] = Field(default_factory=list)
    risk_items: list[str] = Field(default_factory=list)

    @field_validator("skills", "match_reasons", "risk_items", mode="before")
    @classmethod
    def split_text(cls, value):
        if isinstance(value, str):
            return [item.strip() for item in re.split(r"[,，、;；\n]", value) if item.strip()]
        return value


class ExtractSkillsArguments(BaseModel):
    resume_text: str = Field(min_length=1, max_length=20000)
