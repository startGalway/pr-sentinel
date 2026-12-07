"""Deterministic static & heuristic risk analyzer for parsed diffs."""

from __future__ import annotations

import re

from pr_sentinel.models import ParsedDiff, RiskLevel, StaticIssue

_RULES: list[tuple[str, RiskLevel, re.Pattern[str], str]] = [
    (
        "SEC-001",
        RiskLevel.CRITICAL,
        re.compile(
            r"""(?:api_key|secret|password|token|private_key)\s*=\s*["'][^"']{6,}["']""",
            re.IGNORECASE,
        ),
        "Potential hardcoded secret or credential in added code.",
    ),
    (
        "SEC-002",
        RiskLevel.HIGH,
        re.compile(r"""\b(?:eval|exec)\s*\("""),
        "Dynamic code execution via eval()/exec() detected.",
    ),
    (
        "SEC-003",
        RiskLevel.HIGH,
        re.compile(
            r"""(?:execute|raw|query)\s*\(\s*f["'].*\{.*\}""",
            re.IGNORECASE,
        ),
        "Possible SQL injection via f-string interpolation in database query.",
    ),
    (
        "SEC-004",
        RiskLevel.HIGH,
        re.compile(r"""subprocess\.(?:run|Popen|call)\([^)]*shell\s*=\s*True"""),
        "Subprocess invoked with shell=True, risking command injection.",
    ),
    (
        "REL-001",
        RiskLevel.MEDIUM,
        re.compile(r"""^\s*except\s*:\s*$"""),
        "Bare 'except:' catches SystemExit/KeyboardInterrupt and hides bugs.",
    ),
    (
        "REL-002",
        RiskLevel.MEDIUM,
        re.compile(r"""\b(?:verify\s*=\s*False|ssl\._create_unverified_context)\b"""),
        "TLS certificate verification disabled.",
    ),
]


def analyze_static(parsed: ParsedDiff) -> list[StaticIssue]:
    """Run deterministic security and test-gap heuristics on a parsed diff."""
    issues: list[StaticIssue] = []
    source_files_changed = [f for f in parsed.files if not f.is_test and not f.is_deleted]
    test_files_changed = [f for f in parsed.files if f.is_test]

    for diff_file in parsed.files:
        for line_no, content in diff_file.added_lines:
            for rule_id, severity, pattern, message in _RULES:
                if diff_file.is_test and rule_id == "SEC-001":
                    # Test fixtures often contain dummy secrets; downgrade noise.
                    continue
                if pattern.search(content):
                    issues.append(
                        StaticIssue(
                            rule_id=rule_id,
                            severity=severity,
                            file_path=diff_file.path,
                            line=line_no,
                            message=message,
                            snippet=content.strip()[:160],
                        )
                    )

    if source_files_changed and not test_files_changed and parsed.total_additions >= 15:
        issues.append(
            StaticIssue(
                rule_id="TST-001",
                severity=RiskLevel.MEDIUM,
                file_path=source_files_changed[0].path,
                line=None,
                message=(
                    f"{len(source_files_changed)} source file(s) modified "
                    f"(+{parsed.total_additions} lines) with no test file changes."
                ),
                snippet="",
            )
        )

    if parsed.total_additions + parsed.total_deletions > 400:
        issues.append(
            StaticIssue(
                rule_id="MNT-001",
                severity=RiskLevel.LOW,
                file_path=parsed.files[0].path if parsed.files else "unknown",
                line=None,
                message="Large diff (>400 lines changed); consider splitting for safer review.",
                snippet="",
            )
        )

    return issues
