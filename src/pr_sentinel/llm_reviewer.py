"""LLM-powered PR reviewer with Pydantic validation, diff grounding, retry, and fallback."""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any, Literal

import httpx
from pydantic import ValidationError

from pr_sentinel.models import (
    Finding,
    LLMReviewPayload,
    MissingTest,
    ParsedDiff,
    ReviewResult,
    RiskLevel,
    StaticIssue,
)

SimulationMode = Literal["none", "timeout", "invalid_json", "hallucinated_file"]

_SEVERITY_ORDER = {
    RiskLevel.LOW: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.CRITICAL: 3,
}

_SYSTEM_PROMPT = """You are PR-Sentinel, a senior code security and test-coverage reviewer.
Analyze the unified git diff and static analysis findings, then respond ONLY with valid JSON matching this exact schema:
{
  "risk_level": "low" | "medium" | "high" | "critical",
  "summary": "10-600 char concise summary of the PR risk and key changes",
  "findings": [
    {
      "file_path": "exact path from the diff",
      "line": 42,
      "severity": "low" | "medium" | "high" | "critical",
      "title": "short issue title",
      "explanation": "why this matters",
      "suggested_fix": "concrete remediation"
    }
  ],
  "missing_tests": [
    {
      "target_file": "exact path from the diff",
      "scenario": "what edge case or failure mode needs a test",
      "pytest_skeleton": "def test_example():\\n    assert True"
    }
  ],
  "confidence": 0.85
}
Rules:
1. Only cite file_path / target_file values that appear in the provided diff.
2. Do not output markdown fences or any text outside the JSON object.
"""


def _extract_json_text(raw: str) -> str:
    text = raw.strip()
    fence_match = re.match(r"^```(?:json)?\s*\n(.*?)\n```$", text, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    return text


def validate_grounded_payload(raw_text: str, parsed: ParsedDiff) -> LLMReviewPayload:
    """Validate JSON schema and verify all cited files exist in the diff."""
    cleaned = _extract_json_text(raw_text)
    payload = LLMReviewPayload.model_validate_json(cleaned)

    valid_paths = parsed.file_paths
    if valid_paths:
        for finding in payload.findings:
            if finding.file_path not in valid_paths:
                raise ValueError(
                    f"Hallucinated file_path '{finding.file_path}' not present in diff: {sorted(valid_paths)}"
                )
        for test_item in payload.missing_tests:
            if test_item.target_file not in valid_paths:
                raise ValueError(
                    f"Hallucinated target_file '{test_item.target_file}' not present in diff: {sorted(valid_paths)}"
                )
    return payload


def build_deterministic_fallback(
    parsed: ParsedDiff, static_issues: list[StaticIssue]
) -> LLMReviewPayload:
    """Construct a guaranteed-valid review payload from deterministic rules."""
    if static_issues:
        max_sev = max(static_issues, key=lambda i: _SEVERITY_ORDER[i.severity]).severity
    else:
        max_sev = RiskLevel.LOW

    findings = [
        Finding(
            file_path=issue.file_path,
            line=issue.line,
            severity=issue.severity,
            title=f"[{issue.rule_id}] {issue.message[:80]}",
            explanation=issue.message,
            suggested_fix=(
                "Review the flagged line and replace with a safe parameterized or tested alternative."
                if issue.snippet
                else "Add unit tests covering the modified behavior."
            ),
        )
        for issue in static_issues
    ]

    source_files = [f for f in parsed.files if not f.is_test and not f.is_deleted]
    test_files = [f for f in parsed.files if f.is_test]
    missing_tests: list[MissingTest] = []
    if source_files and not test_files:
        target = source_files[0].path
        safe_name = re.sub(r"[^a-zA-Z0-9_]", "_", target.rsplit("/", 1)[-1].split(".")[0])
        missing_tests.append(
            MissingTest(
                target_file=target,
                scenario=f"Verify core behavior and error handling for changes in {target}.",
                pytest_skeleton=(
                    f"def test_{safe_name}_edge_case():\n"
                    f"    # TODO: exercise modified logic in {target}\n"
                    f"    assert True"
                ),
            )
        )

    if static_issues:
        summary = (
            f"Deterministic fallback review: detected {len(static_issues)} static/test-gap "
            f"issue(s) across {len(parsed.files)} file(s); highest severity is {max_sev.value}."
        )
    else:
        summary = (
            f"Deterministic fallback review: no static risk patterns found across "
            f"{len(parsed.files)} file(s) (+{parsed.total_additions}/-{parsed.total_deletions})."
        )

    return LLMReviewPayload(
        risk_level=max_sev,
        summary=summary,
        findings=findings,
        missing_tests=missing_tests,
        confidence=0.65 if static_issues else 0.55,
    )


def _build_user_prompt(parsed: ParsedDiff, static_issues: list[StaticIssue]) -> str:
    file_list = "\n".join(
        f"- {f.path} (+{f.additions}/-{f.deletions}, test={f.is_test})" for f in parsed.files
    )
    static_text = (
        "\n".join(
            f"- [{i.rule_id}] ({i.severity.value}) {i.file_path}:{i.line or '-'}: {i.message}"
            for i in static_issues
        )
        or "None"
    )
    truncated_diff = parsed.raw_diff[:6000]
    return (
        f"Changed files:\n{file_list}\n\n"
        f"Static analyzer findings:\n{static_text}\n\n"
        f"Unified diff:\n{truncated_diff}"
    )


def _call_openai_compatible(
    messages: list[dict[str, str]],
    base_url: str,
    api_key: str,
    model: str,
    timeout: float,
) -> str:
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, headers=headers, json=body)
        resp.raise_for_status()
        data = resp.json()
    return data["choices"][0]["message"]["content"]


def review_diff(
    parsed: ParsedDiff,
    static_issues: list[StaticIssue],
    *,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float = 15.0,
    simulate_failure: SimulationMode = "none",
) -> ReviewResult:
    """Run LLM review with 1x schema/grounding retry and deterministic fallback."""
    resolved_base_url = base_url or os.getenv("PR_SENTINEL_BASE_URL", "http://127.0.0.1:8788/v1")
    resolved_api_key = api_key or os.getenv("PR_SENTINEL_API_KEY", "local")
    resolved_model = model or os.getenv("PR_SENTINEL_MODEL", "glm-4")

    diff_summary = {
        "files": len(parsed.files),
        "additions": parsed.total_additions,
        "deletions": parsed.total_deletions,
    }

    start = time.perf_counter()
    messages: list[dict[str, str]] = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": _build_user_prompt(parsed, static_issues)},
    ]

    validation_errors: list[str] = []
    attempts = 0
    fallback_reason: str | None = None

    for attempt in range(1, 3):
        attempts = attempt
        try:
            if simulate_failure == "timeout":
                raise httpx.ReadTimeout("Simulated LLM request timeout")
            if simulate_failure == "invalid_json":
                raw_content = "Here is my review: {not valid json!!!"
            elif simulate_failure == "hallucinated_file":
                raw_content = json.dumps(
                    {
                        "risk_level": "high",
                        "summary": "Detected a vulnerability in a non-existent file.",
                        "findings": [
                            {
                                "file_path": "src/nonexistent_hallucinated_module.py",
                                "line": 12,
                                "severity": "high",
                                "title": "Hallucinated finding",
                                "explanation": "LLM invented a file path not in the diff.",
                                "suggested_fix": "Reject ungrounded findings.",
                            }
                        ],
                        "missing_tests": [],
                        "confidence": 0.91,
                    }
                )
            else:
                raw_content = _call_openai_compatible(
                    messages=messages,
                    base_url=resolved_base_url,
                    api_key=resolved_api_key,
                    model=resolved_model,
                    timeout=timeout,
                )

            payload = validate_grounded_payload(raw_content, parsed)
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return ReviewResult(
                source="llm",
                model_name=resolved_model,
                attempts=attempts,
                fallback_reason=None,
                validation_errors=validation_errors,
                latency_ms=elapsed_ms,
                diff_summary=diff_summary,
                static_issues=static_issues,
                review=payload,
            )
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            err_msg = f"Attempt {attempt} validation failed: {exc}"
            validation_errors.append(err_msg)
            fallback_reason = err_msg
            messages.append({"role": "assistant", "content": raw_content})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Your previous response failed validation: {exc}\n"
                        "Return ONLY valid JSON matching the schema and citing only files in the diff."
                    ),
                }
            )
        except (httpx.HTTPError, KeyError, IndexError) as exc:
            err_msg = f"Attempt {attempt} LLM transport error: {exc}"
            validation_errors.append(err_msg)
            fallback_reason = err_msg
            break

    fallback_payload = build_deterministic_fallback(parsed, static_issues)
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return ReviewResult(
        source="fallback",
        model_name=resolved_model,
        attempts=attempts,
        fallback_reason=fallback_reason,
        validation_errors=validation_errors,
        latency_ms=elapsed_ms,
        diff_summary=diff_summary,
        static_issues=static_issues,
        review=fallback_payload,
    )
