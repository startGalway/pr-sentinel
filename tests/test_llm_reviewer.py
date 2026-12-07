"""Tests for LLM reviewer, schema validation, diff grounding, and fallback."""

import json

import httpx
import pytest

from pr_sentinel import llm_reviewer
from pr_sentinel.diff_parser import parse_unified_diff
from pr_sentinel.models import RiskLevel
from pr_sentinel.samples import SAMPLE_PRS
from pr_sentinel.static_analyzer import analyze_static


def _valid_llm_response(file_path: str) -> str:
    return json.dumps(
        {
            "risk_level": "high",
            "summary": "SQL f-string interpolation and hardcoded token detected in auth module.",
            "findings": [
                {
                    "file_path": file_path,
                    "line": 16,
                    "severity": "high",
                    "title": "Parameterized SQL required",
                    "explanation": "Interpolating keyword directly into SQL allows injection.",
                    "suggested_fix": "Use parameterized placeholders (?) in conn.execute().",
                }
            ],
            "missing_tests": [
                {
                    "target_file": file_path,
                    "scenario": "Test search_users with SQL metacharacters like quotes.",
                    "pytest_skeleton": "def test_search_users_escapes_quotes():\n    assert True",
                }
            ],
            "confidence": 0.9,
        }
    )


def test_valid_llm_response_passes_grounding(monkeypatch):
    parsed = parse_unified_diff(SAMPLE_PRS["auth_sqli_risk"]["diff"])
    static_issues = analyze_static(parsed)

    monkeypatch.setattr(
        llm_reviewer,
        "_call_openai_compatible",
        lambda **kwargs: f"```json\n{_valid_llm_response('src/auth/users.py')}\n```",
    )

    result = llm_reviewer.review_diff(parsed, static_issues)
    assert result.source == "llm"
    assert result.attempts == 1
    assert result.review.risk_level == RiskLevel.HIGH
    assert result.review.findings[0].file_path == "src/auth/users.py"


def test_retry_recovers_after_hallucinated_file(monkeypatch):
    parsed = parse_unified_diff(SAMPLE_PRS["auth_sqli_risk"]["diff"])
    static_issues = analyze_static(parsed)

    responses = iter(
        [
            _valid_llm_response("src/hallucinated/ghost.py"),
            _valid_llm_response("src/auth/users.py"),
        ]
    )
    monkeypatch.setattr(llm_reviewer, "_call_openai_compatible", lambda **kwargs: next(responses))

    result = llm_reviewer.review_diff(parsed, static_issues)
    assert result.source == "llm"
    assert result.attempts == 2
    assert len(result.validation_errors) == 1
    assert "Hallucinated" in result.validation_errors[0]


@pytest.mark.parametrize("mode", ["timeout", "invalid_json", "hallucinated_file"])
def test_simulated_failures_trigger_deterministic_fallback(mode):
    parsed = parse_unified_diff(SAMPLE_PRS["auth_sqli_risk"]["diff"])
    static_issues = analyze_static(parsed)

    result = llm_reviewer.review_diff(parsed, static_issues, simulate_failure=mode)
    assert result.source == "fallback"
    assert result.fallback_reason is not None
    assert result.review.risk_level == RiskLevel.CRITICAL
    assert len(result.review.findings) == len(static_issues)


def test_transport_error_triggers_fallback(monkeypatch):
    parsed = parse_unified_diff(SAMPLE_PRS["missing_tests_feature"]["diff"])
    static_issues = analyze_static(parsed)

    def _fail(**kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(llm_reviewer, "_call_openai_compatible", _fail)

    result = llm_reviewer.review_diff(parsed, static_issues)
    assert result.source == "fallback"
    assert result.attempts == 1
    assert result.review.missing_tests
