"""Pydantic data models for diff parsing, static analysis, and LLM review."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DiffFile(BaseModel):
    path: str
    is_new: bool = False
    is_deleted: bool = False
    is_test: bool = False
    added_lines: list[tuple[int, str]] = Field(default_factory=list)
    removed_lines: list[tuple[int, str]] = Field(default_factory=list)
    hunks: list[str] = Field(default_factory=list)

    @property
    def additions(self) -> int:
        return len(self.added_lines)

    @property
    def deletions(self) -> int:
        return len(self.removed_lines)


class ParsedDiff(BaseModel):
    files: list[DiffFile] = Field(default_factory=list)
    raw_diff: str = ""

    @property
    def total_additions(self) -> int:
        return sum(f.additions for f in self.files)

    @property
    def total_deletions(self) -> int:
        return sum(f.deletions for f in self.files)

    @property
    def file_paths(self) -> set[str]:
        return {f.path for f in self.files}


class StaticIssue(BaseModel):
    rule_id: str
    severity: RiskLevel
    file_path: str
    line: int | None = None
    message: str
    snippet: str = ""


class Finding(BaseModel):
    file_path: str = Field(..., min_length=1)
    line: int | None = Field(default=None, ge=1)
    severity: RiskLevel
    title: str = Field(..., min_length=3, max_length=140)
    explanation: str = Field(..., min_length=5)
    suggested_fix: str = Field(..., min_length=3)


class MissingTest(BaseModel):
    target_file: str = Field(..., min_length=1)
    scenario: str = Field(..., min_length=5)
    pytest_skeleton: str = Field(..., min_length=10)


class LLMReviewPayload(BaseModel):
    """Schema that the LLM must conform to."""

    risk_level: RiskLevel
    summary: str = Field(..., min_length=10, max_length=600)
    findings: list[Finding] = Field(default_factory=list)
    missing_tests: list[MissingTest] = Field(default_factory=list)
    confidence: float = Field(..., ge=0.0, le=1.0)

    @field_validator("summary")
    @classmethod
    def strip_summary(cls, v: str) -> str:
        return v.strip()


class ReviewResult(BaseModel):
    """Final review output including provenance and validation telemetry."""

    source: Literal["llm", "fallback"]
    model_name: str
    attempts: int = Field(ge=1)
    fallback_reason: str | None = None
    validation_errors: list[str] = Field(default_factory=list)
    latency_ms: int = Field(ge=0)
    diff_summary: dict[str, int]
    static_issues: list[StaticIssue] = Field(default_factory=list)
    review: LLMReviewPayload
